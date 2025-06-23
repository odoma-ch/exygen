import time
import random
import logging
from tqdm import tqdm
from datetime import datetime
from rdflib import Graph, URIRef
from rdflib.plugins.stores import sparqlstore
from concurrent.futures import ThreadPoolExecutor
from rdflib.namespace import RDF, RDFS, FOAF, XSD

import torch
import torch.nn.functional as F
from transformers import AutoTokenizer, AutoModel

from sparql_queries import (
    TRIPLET_COUNT_QUERY,
    RANDOMIZED_NODE_SELECTION_QUERY,
)


logging.getLogger().setLevel(logging.INFO)


def get_graph_and_store(endpoint: str):
    """
    Get the graph and store from the endpoint.
    """
    store = sparqlstore.SPARQLStore(query_endpoint=endpoint)
    g = Graph(store=store)

    return g, store


def get_number_of_triples(
    g: Graph, store: sparqlstore.SPARQLStore, threshold: float = 0.15
):
    start_time = datetime.now()
    results = g.query(TRIPLET_COUNT_QUERY)
    total_triples = int([str(row[0]) for row in results][0])
    logging.info(f"Total triples: {total_triples} with threshold: {threshold}")
    threshold = int(total_triples * threshold)
    end_time = datetime.now()
    logging.info(f"Time taken to get total triples: {end_time - start_time}")

    return total_triples, threshold


def get_random_nodes(g: Graph, num_nodes: int = 10):
    start_time = datetime.now()
    results = g.query(RANDOMIZED_NODE_SELECTION_QUERY.format(num_nodes=num_nodes))
    random_nodes = [row[0] for row in results]
    end_time = datetime.now()
    logging.info(f"Time taken to get random nodes: {end_time - start_time}")
    return random_nodes


def get_neighbors(node: URIRef, store: sparqlstore.SPARQLStore):
    """
    Get the neighbors of a node by serializing and looking at both the incoming and outgoing edges.

    Args:
      node: The node to get the neighbors of

    Returns:
      A list of neighbors
    """

    max_retries = 3
    retry_delay = 2  # seconds
    success = False

    GET_NEIGHBORS_QUERY = f"""
    SELECT DISTINCT ?subject ?predicate ?object
    WHERE {{
        {{
            {node.n3()} ?predicate ?object .
            BIND({node.n3()} AS ?subject)
        }}
        UNION
        {{
            ?subject ?predicate {node.n3()} .
            BIND({node.n3()} AS ?object)
        }}
    }}
    """

    g = Graph(store=store)
    time.sleep(random.uniform(0.5, 1.0))
    for attempt in range(max_retries):
        try:
            results = g.query(GET_NEIGHBORS_QUERY)
            return [(row[0], row[1], row[2]) for row in results]
        except Exception as e:
            if attempt < max_retries - 1:  # Not the last attempt
                logging.warning(
                    f"Attempt {attempt + 1} failed: {e}. Retrying in {retry_delay} seconds..."
                )
                time.sleep(retry_delay)
                retry_delay *= 2  # Exponential backoff: 2s, 4s, 8s
            else:
                logging.error(
                    f"All {max_retries} attempts failed to get neighbors for {node}: {e}"
                )
                return []


def triples_to_turtle(triples_list: list, output_file: str = None):
    """
    Convert a list of RDF triples to Turtle format.

    Args:
        triples_list: List of tuples (subject, predicate, object)
        output_file: Optional file path to save the turtle output

    Returns:
        String containing the Turtle serialization
    """
    g = Graph()

    g.bind("rdf", RDF)
    g.bind("rdfs", RDFS)
    g.bind("foaf", FOAF)
    g.bind("xsd", XSD)

    for triple in triples_list:
        subject, predicate, obj = triple
        g.add((subject, predicate, obj))

    turtle_output = g.serialize(format="turtle")

    if output_file:
        with open(output_file, "w", encoding="utf-8") as f:
            f.write(turtle_output)
        print(f"Turtle output saved to {output_file}")

    return turtle_output


def get_model(model_name: str = "Qwen/Qwen3-Embedding-0.6B"):
    # model_name = "w601sxs/b1ade-embed-kd" ## previous model embedding used
    # mode_max_length = 4096

    output_attentions = False
    tokenizer = AutoTokenizer.from_pretrained(
        model_name, padding_side="left", trust_remote_code=True
    )
    model = AutoModel.from_pretrained(
        model_name,
        trust_remote_code=True,
        output_attentions=output_attentions,
        torch_dtype=torch.bfloat16,
        attn_implementation="flash_attention_2",
    )
    device_type = "cuda" if torch.cuda.is_available() else "cpu"
    model = model.to(device_type)

    return tokenizer, model, device_type


def mean_pooling(model_output: torch.Tensor, attention_mask: torch.Tensor):
    token_embeddings = model_output
    input_mask_expanded = (
        attention_mask.unsqueeze(-1).expand(token_embeddings.size()).float()
    )
    return torch.sum(token_embeddings * input_mask_expanded, 1) / torch.clamp(
        input_mask_expanded.sum(1), min=1e-9
    )


def get_neighbor_description(tuple_: tuple[URIRef, sparqlstore.SPARQLStore]):
    node, store = tuple_
    try:
        time.sleep(random.uniform(2.0, 5.0))
        g = Graph(store=store)
        return "\n".join(f"{pred}, {obj}" for pred, obj in g.predicate_objects(node))
    except Exception as e:
        logging.error(f"Error getting neighbor description for {node}: {e}")
        return ""


def get_neighbors_based_on_semantics(
    node: URIRef,
    neighbors: list,
    tokenizer: AutoTokenizer,
    model: AutoModel,
    store: sparqlstore.SPARQLStore,
    device_type: str,
    model_max_length: int = 2048,
    workers_num_for_query: int = 40,
    batch_size: int = 256,
    similarity_threshold: float = 0.80,
    hybrid_degree_mode: bool = False,
):
    """Get the neighbors of a node based on the semantics of the neighbors."""
    nodes_for_embeddings = []

    if hybrid_degree_mode:
        nodes_for_embeddings = get_degree_of_nodes(neighbors, store)
    else:
        for n in neighbors:
            if isinstance(n[0], URIRef) and n[0] != node:
                nodes_for_embeddings.append(n[0])
            if isinstance(n[2], URIRef) and n[2] != node:
                nodes_for_embeddings.append(n[2])

    nodes_for_embeddings = [node] + nodes_for_embeddings
    with ThreadPoolExecutor(max_workers=workers_num_for_query) as executor:
        neighborhood_descriptions = list(
            tqdm(
                executor.map(
                    get_neighbor_description,
                    [(node, store) for node in nodes_for_embeddings],
                ),
                total=len(nodes_for_embeddings),
            )
        )

    # initialize list to store batch results (and concatenate them later)
    # attention_masks = [] # needed if the model output needs to be mean pooled
    all_outputs = []
    total_samples = len(neighborhood_descriptions)

    # update the first description to be the query
    query = "Given this node, find the neighbors that are most similar to it: "
    neighborhood_descriptions[0] = query + neighborhood_descriptions[0]
    # calculate max length (512, tokenizer.model_max_length) since we are doing mean pooling later so that the attention mask is the same size
    encoded_input = tokenizer(
        neighborhood_descriptions,
        padding="max_length",
        max_length=model_max_length,
        truncation=True,
        return_tensors="pt",
    )

    logging.info(f"Starting to embed neighbors at device: {device_type}")
    with torch.no_grad():
        for i in tqdm(range(0, total_samples, batch_size)):
            end_idx = min(i + batch_size, total_samples)

            batch_input_ids = encoded_input["input_ids"][i:end_idx].to(device_type)
            batch_attention_mask = encoded_input["attention_mask"][i:end_idx].to(
                device_type
            )

            batch_output = model(
                input_ids=batch_input_ids, attention_mask=batch_attention_mask
            )
            all_outputs.append(batch_output.last_hidden_state[:, -1].cpu())
            # attention_masks.append(batch_attention_mask.cpu())

            del batch_output, batch_input_ids, batch_attention_mask
            torch.cuda.empty_cache()

    del encoded_input

    merged_output = torch.cat(all_outputs, dim=0)
    logging.info(f"merged output shape: {merged_output.shape}")
    # merged_attention_masks = torch.cat(attention_masks, dim=0)
    # sentence_embeddings = mean_pooling(merged_output, merged_attention_masks)

    similarity_scores = F.cosine_similarity(
        merged_output[0:1], merged_output[1:], dim=1
    ).tolist()
    logging.info(f"similarity scores: {similarity_scores}")
    scores_with_index = zip(range(len(similarity_scores)), similarity_scores)
    sorted_scores_with_index = sorted(
        scores_with_index, key=lambda x: x[1], reverse=False
    )
    selected_neighbors = [
        nodes_for_embeddings[_[0]]
        for _ in sorted_scores_with_index
        if _[1] < similarity_threshold and _[0] != 0
    ]

    logging.info(f"Selected neighbors: {len(selected_neighbors)}")
    return selected_neighbors if len(selected_neighbors) > 0 else neighbors


def get_degree_of_nodes(
    neighbors: list,
    store: sparqlstore.SPARQLStore,
    top_n: int = 10,
    offset: int = 50,
    sample_not_high_degree: bool = False,
):
    """Get the degree of nodes in the neighbors list."""
    nodes = []
    degree_results = []

    for row in neighbors:
        # do not consider if the node is a literal or blank node
        if isinstance(row[0], URIRef):
            nodes.append(f"<{row[0]}>")
        if isinstance(row[2], URIRef):
            nodes.append(f"<{row[2]}>")

    nodes_set = list(set(nodes))

    # commented out because it is not parallelized
    # def get_degree(index: int):
    #     g = Graph(store=store)
    #     nodes_str = " ".join(nodes_set[index : index + offset])
    #     degree_query = f"""
    #     SELECT ?node (COUNT(?connection) as ?degree)
    #     WHERE {{
    #         VALUES ?node {{ {nodes_str} }}
    #         {{
    #             ?node ?p ?connection .
    #         }} UNION {{
    #             ?connection ?p ?node .
    #         }}
    #     }}
    #     GROUP BY ?node
    #     """
    #     try:
    #         chunked_results = g.query(degree_query)
    #         return list(chunked_results)
    #     except Exception as e:
    #         logging.error(f"Error getting degree of nodes: {e}, skipping it with degree_results: {len(degree_results)}")
    #         return []

    # with ThreadPoolExecutor(max_workers=max_workers) as executor:
    #     degree_results = list(executor.map(get_degree, range(0, len(nodes_set), offset)))

    # degree_results = sum(degree_results, [])

    g = Graph(store=store)

    for i in tqdm(range(0, len(nodes_set), offset), desc="Getting degree of nodes"):
        nodes_str = " ".join(nodes_set[i : i + offset])
        degree_query = f"""
        SELECT ?node (COUNT(?connection) as ?degree) 
        WHERE {{
            VALUES ?node {{ {nodes_str} }}
            {{
                ?node ?p ?connection .
            }} UNION {{
                ?connection ?p ?node .
            }}
        }}
        GROUP BY ?node
        """

        # Retry logic
        max_retries = 3
        retry_delay = 2  # seconds
        success = False

        for attempt in range(max_retries):
            try:
                chunked_results = g.query(degree_query)
                degree_results.extend(list(chunked_results))
                success = True
                break
            except Exception as e:
                if attempt < max_retries - 1:  # Not the last attempt
                    logging.warning(
                        f"Attempt {attempt + 1} failed: {e}. Retrying in {retry_delay} seconds..."
                    )
                    time.sleep(retry_delay)
                    retry_delay *= 2  # Exponential backoff: 2s, 4s, 8s
                else:
                    logging.error(
                        f"All {max_retries} attempts failed to get degree of nodes: {e}, skipping it with degree_results: {len(degree_results)}"
                    )

        if not success:
            logging.info(f"Skipped chunk for {i} after {max_retries} failed attempts")
    # take the neighbors with the highest degree and then return the neighbors
    sorted_results = sorted(degree_results, key=lambda x: int(x[1]), reverse=True)
    return (
        [t[0] for t in sorted_results[:top_n]]
        if not sample_not_high_degree
        else [t[0] for t in sorted_results[:top_n]]
        + [t[0] for t in sorted_results[-top_n:]]
    )
