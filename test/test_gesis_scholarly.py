import os
import logging

import rdflib
from rdflib import Graph
from rdflib import Namespace
from pyshex.shex_evaluator import ShExEvaluator
from pyshex.utils.sparql_query import SPARQLQuery
from pyshex.user_agent import SlurpyGraphWithAgent

logging.getLogger().setLevel(logging.INFO)


current_dir = os.getcwd()
sparql_endpoint = "https://data.gesis.org/gesiskg/sparql"

# get the graph and all the namespaces
g = Graph()
g.parse(f"{current_dir}/test/artifacts/void/void-gesis.ttl", format="turtle")
namespaces_list = g.namespaces()

# make a prefix string for sparql query for focus nodes
prefixes_str = ""
for prefix, namespace in namespaces_list:
    prefixes_str += f"PREFIX {prefix}:     <{namespace}>\n"

shex_filename = f"{current_dir}/test/artifacts/shex/shex_result_2025-05-09T02-12-42.txt"
with open(shex_filename, "r", encoding="utf-8") as file:
    shex = file.read()

# make a sparql query to get a sample of items for scholarly articles
class_type = "schema:ScholarlyArticle"
sparql_query = f"""
{prefixes_str}

SELECT DISTINCT ?item WHERE {{
  ?item rdf:type {class_type}
}}
LIMIT 5
"""

# evaluate the shex expression
namespace_type = "https://schema.org/"
SCHEMA = Namespace(namespace_type)
start_node = SCHEMA.ScholarlyArticle
print("about to run the evaluator")


def run_evaluator(
    sparql_endpoint: str, shex: str, sparql_query: str, start_node: rdflib.term.URIRef
):
    """
    Run the ShExEvaluator on the given sparql endpoint, shex expression, sparql query, and start node.

    Args:
        sparql_endpoint (str): The sparql endpoint to use.
        shex (str): The shex expression to use.
        sparql_query (str): The sparql query to use.
        start_node (rdflib.term.URIRef): The start node to use.
    """
    result = ShExEvaluator(
        SlurpyGraphWithAgent(sparql_endpoint),
        shex,
        SPARQLQuery(sparql_endpoint, sparql_query).focus_nodes(),
        start=start_node,
    ).evaluate()

    # get the results for running the shex expression
    for r in result:
        if not r.result:
            logging.error(f"{r.focus}: FAIL: {r.reason}\n\n")
        else:
            logging.info(f"{r.focus}: PASS\n")


run_evaluator(sparql_endpoint, shex, sparql_query, start_node)
