import time
import json
import rdflib
import random
import logging
from tqdm import tqdm
from scipy import stats
from datetime import datetime
from collections import defaultdict
from rdflib.plugins.stores import sparqlstore

from methods import get_random_nodes, get_graph_and_store


logging.getLogger().setLevel(logging.INFO)


def get_graph_from_turtle_file(filename: str):
    """
    Get a graph from a turtle file.

    Args:
        filename: The path to the turtle file.

    Returns:
        A graph object from rdflib.
    """
    g = rdflib.Graph()
    g.parse(filename, format="turtle")
    return g


def get_random_nodes_sample(
    num_nodes_list: list[int], endpoint: str, use_better_query: bool = True
):
    """
    Get a random sample of nodes from the endpoint.

    :params: num_nodes_list: list of number of nodes to sample
    :params: endpoint: endpoint to get the random nodes from
    :params: use_better_query: whether to use the better query or not
    """
    g, store = get_graph_and_store(endpoint)
    result_sample = dict()
    for n in num_nodes_list:
        random_nodes = get_random_nodes(g, n, use_better_query)
        result_sample[n] = random_nodes
        logging.info(f"Random sample for {n} nodes extracted for {endpoint}")

    return result_sample


def get_ground_truth_predicates(endpoint: str):
    """
    Get the ground truth predicates from the graph.

    :params: endpoint: endpoint to get the predicates from
    """
    store = sparqlstore.SPARQLStore(query_endpoint=endpoint)
    query = """
    SELECT ?predicate (COUNT(?predicate) as ?count) WHERE {
        ?subject ?predicate ?object .
    }
    GROUP BY ?predicate
    ORDER BY DESC(?count)
    """
    results = store.query(query)
    # remove the openlinksw one - since they are internal predicates
    predicates = [str(row[0]) for row in results if "openlinksw" not in str(row[0])]
    return predicates


def get_count_for_predicate(endpoint: str, predicate_uri: str, debug: bool = False):
    """
    Calculating SPARQL queries for predicate with counts.

    :params: endpoint: endpoint to get the count from
    :params: predicate_uri: predicate to get the count from
    :params: debug: whether to print the time taken
    """
    start_time = datetime.now()
    store = sparqlstore.SPARQLStore(query_endpoint=endpoint)
    query = f"""
    SELECT (COUNT(*) as ?count) WHERE {{
        ?subject <{predicate_uri}> ?object .
    }}
    """

    count = int(list(store.query(query))[0][0])
    end_time = datetime.now()
    if debug:
        logging.info(f"Time taken: {end_time - start_time}")
    return {predicate_uri: count}


def get_predicates(graph: rdflib.Graph, debug: bool = False):
    """
    Using graph.predicates() method from rdflib to get all the predicates in the graph.

    :params: graph: graph to get the predicates from
    :params: debug: whether to print the time taken
    """
    start_time = datetime.now()
    predicates = set(graph.predicates())
    end_time = datetime.now()

    logging.info(f"Found {len(predicates)} unique predicates")
    logging.info(f"Time taken: {end_time - start_time}")

    # if debug:
    #     for predicate in sorted(predicates):
    #         logging.info(f"  {predicate}")

    return [str(_) for _ in predicates]


def get_triplet_count(endpoint: str):
    """
    Get total triplet count from the endpoint.

    :params: endpoint: endpoint to get the triplet count from
    """
    store = sparqlstore.SPARQLStore(query_endpoint=endpoint)
    query = "SELECT (COUNT(*) as ?count) WHERE { ?s ?p ?o . }"
    result = store.query(query)
    return int(list(result)[0][0])


def get_degree_count(node: str, r_dict: dict, endpoint: str):
    """
    Function gets the degree count for the node from the SPARQL endpoint.

    :params: node: node to get the degree count for
    :params: r_dict: dictionary to store the degree count or check for it
    :params: endpoint: endpoint to get the degree count from
    """
    if "degree_nodes" not in r_dict[node]:
        degree_query = f"""
        SELECT COUNT(?connection) as ?degree
        WHERE {{
            {{
                <{node}> ?p ?connection .
            }} UNION {{
                ?connection ?p <{node}> .
            }}
        }}
        """
        store = sparqlstore.SPARQLStore(query_endpoint=endpoint)
        result = store.query(degree_query)
        r_dict[node]["degree_nodes"] = list(result)

    # add sleep for the rate limit
    time.sleep(random.uniform(0.1, 0.5))
    return len(r_dict[node]["degree_nodes"])


def scipy_mann_whitney_basic(filepath: str, endpoint: str):
    """
    Use the SciPy library to perform a Mann-Whitney U test on two degree sequences.

    Reference: https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.mannwhitneyu.html

    :params: filepath: path to the turtle file
    :params: endpoint: endpoint to get the degree count from
    """

    # get the degree count of these nodes from the endpoint
    ground_truth_node_degrees = dict()
    cache_results = json.load(open("cache_results.json", "r"))
    for _ in cache_results:
        ground_truth_node_degrees[_] = get_degree_count(_, cache_results, endpoint)

    graph = get_graph_from_turtle_file(filepath)
    # get all the triplets
    degree_count = defaultdict(int)
    for s, p, o in graph:
        degree_count[s] += 1
        degree_count[o] += 1

    extracted_node_degrees = dict(degree_count)
    logging.info("Extracted degree for extracted network")

    degree_sequence_1 = [
        extracted_node_degrees[rdflib.term.URIRef(node)]
        for node in ground_truth_node_degrees
    ]
    degree_sequence_2 = [
        ground_truth_node_degrees[node] for node in ground_truth_node_degrees
    ]

    logging.info(f"Extracted network size: {len(degree_sequence_1)} nodes")
    logging.info(f"Ground truth network size: {len(degree_sequence_2)} nodes")

    statistic, p_value = stats.mannwhitneyu(
        degree_sequence_1, degree_sequence_2, alternative="two-sided", method="auto"
    )

    logging.info(f"Mann-Whitney U statistic: {statistic}")
    logging.info(f"p-value: {p_value}")

    # p-value < 0.05 means that the two degree sequences are significantly different.
    return statistic, p_value
