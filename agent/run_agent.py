import os
import httpx
import shutil
import logging
from typing import Annotated
from dataclasses import dataclass

from langchain_ollama import ChatOllama
from typing_extensions import TypedDict
from langchain_litellm import ChatLiteLLM
from langchain_core.runnables import RunnableConfig

from langgraph.runtime import Runtime
from langgraph.graph import StateGraph
from langgraph.prebuilt import ToolNode
from langchain_openai import ChatOpenAI
from langgraph.prebuilt import tools_condition
from langgraph.graph.message import add_messages
from langgraph.checkpoint.memory import InMemorySaver

from models import ContextSchema
from helper_functions import get_embeddings_for_chunks, load_shex_file, chunk_shex_file
from tools import CustomShexRetrieverTool, validate_sparql_tool, generate_hypothetical_description_tool

USE_OLLAMA = True if os.getenv("LOCAL_MODE") == "True" else False
shutil.rmtree("./chroma_db", ignore_errors=True)

shex_content = load_shex_file("../test/artifacts/shex/shex_2025-08-11T17-01-11_oc_meta.ttl")
shex_prefixes, shex_chunks, chunk_titles = chunk_shex_file(shex_content)

collection_name = "opencitations_meta_shex"
shex_vector_store = get_embeddings_for_chunks(collection_name, shex_chunks)

retriever_tool = CustomShexRetrieverTool(vectorstore=shex_vector_store, k=3)

# set the tokenizers parallelism to be false to avoid the warning at the start
os.environ["TOKENIZERS_PARALLELISM"] = "false"

if USE_OLLAMA:
    llm = ChatOllama(
        model="qwen3:30b-a3b",
        temperature=0.7,
    )
    tools = [retriever_tool, validate_sparql_tool]
    llm_with_tools = llm.bind_tools(tools)
else:
    http_client = httpx.Client(verify=False)
    llm = ChatOpenAI(
        base_url="https://quagga-llm-route-graphia-app1-staging.apps.bst2.paas.psnc.pl/v1",
        model="Qwen3-Coder-30B-A3B-Instruct-Q8_0.gguf",
        api_key="sk-0672d2a9fac84048ab645c088c6d5642",
        temperature=0.7,
        http_client=http_client,
        max_tokens=None
    )
    tools = [retriever_tool, validate_sparql_tool]
    llm_with_tools = llm.bind_tools(tools)

class State(TypedDict):
    messages: Annotated[list, add_messages]


def sparql_chat(state: State, config: RunnableConfig):
    runtime = config["configurable"]["__pregel_runtime"]
    shex_prefixes = runtime.context["shex_prefixes"]
    if shex_prefixes:
        state["messages"].insert(0, ("system", shex_prefixes))
    return {"messages": [llm_with_tools.invoke(state["messages"])]}


graph_builder = StateGraph(State)
graph_builder.add_node("sparql_chat_agent", sparql_chat)

tool_node = ToolNode(tools=[retriever_tool, validate_sparql_tool])
graph_builder.add_node("tools", tool_node)

graph_builder.add_conditional_edges("sparql_chat_agent", tools_condition)
graph_builder.add_edge("tools", "sparql_chat_agent")
graph_builder.set_entry_point("sparql_chat_agent")

checkpointer = InMemorySaver()
# use postgres db as checkpointer as later
graph = graph_builder.compile(checkpointer=checkpointer)
# print(graph.get_graph().draw_ascii())

config = {"configurable": {"thread_id": "1"}}

while True:
    user_input = input("User: ")
    if user_input.lower() in ["/bye", "/quit", "/exit", "bye", "quit", "exit"]:
        print("Goodbye!")
        break

    prefixes_str = "You might need to use these prefixes in the SPARQL query: " + shex_prefixes

    for event in graph.stream(
        {"messages": [("user", user_input)]},
        config, context={"sparql_endpoint": "https://sparql.opencitations.net/meta", 
        "shex_prefixes": prefixes_str, "chunk_titles": chunk_titles}):
        for value in event.values():
            if value["messages"]:
                latest_message = value["messages"][-1]
                logging.info(f"Assistant: {latest_message.content}")
