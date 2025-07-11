import rdflib
import logging
from scipy import stats
from datetime import datetime
from collections import defaultdict
from rdflib.plugins.stores import sparqlstore


logging.getLogger().setLevel(logging.INFO)



def get_graph_from_turtle_file(filename: str):
    """Get a graph from a turtle file."""
    g = rdflib.Graph()
    g.parse(filename, format="turtle")
    return g


def get_ground_truth_predicates(endpoint: str):
    """Get the ground truth predicates from the graph."""
    store = sparqlstore.SPARQLStore(query_endpoint=endpoint)
    query = """
    SELECT ?predicate (COUNT(?predicate) as ?count) WHERE {
        ?subject ?predicate ?object .
    }
    GROUP BY ?predicate
    ORDER BY DESC(?count)
    """
    results = store.query(query)
    # remove the default to rdf to sql mapping predicates
    predicates = [str(row[0]) for row in results]
    return predicates


def get_count_for_predicate(endpoint: str, predicate_uri: str, debug: bool = False):
    """
    Calculating SPARQL queries for predicate with counts.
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


def scipy_mann_whitney_basic(filepath: str, endpoint: str):
    """
    Use the SciPy library to perform a Mann-Whitney U test on two degree sequences.

    Reference: https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.mannwhitneyu.html
    """

    graph = get_graph_from_turtle_file(filepath)

    # get all the triplets 
    degree_count = defaultdict(int)
    for s, p, o in graph:
        degree_count[s] += 1
        degree_count[o] += 1 

    extracted_node_degrees = dict(degree_count)

    # get the degree count of these nodes from the endpoint
    store = sparqlstore.SPARQLStore(query_endpoint=endpoint)
    ground_truth_node_degrees = dict()
    for node in extracted_node_degrees:
        query = f"""
        SELECT (COUNT(*) as ?totalDegree) WHERE {{
            {{
                <{node}> ?predicate ?object .
            }}
            UNION
            {{
                ?subject ?predicate <{node}> .
            }}
        }}
        """
        results = int(list(store.query(query))[0][0])
        ground_truth_node_degrees[node] = results

    degree_sequence_1 = [extracted_node_degrees[node] for node in extracted_node_degrees]
    degree_sequence_2 = [ground_truth_node_degrees[node] for node in extracted_node_degrees]

    logging.info(f"Extracted network size: {len(degree_sequence_1)} nodes")
    logging.info(f"Ground truth network size: {len(degree_sequence_2)} nodes")

    statistic, p_value = stats.mannwhitneyu(
        degree_sequence_1, 
        degree_sequence_2, 
        alternative="two-sided",
        method="auto"
    )

    logging.info(f"Mann-Whitney U statistic: {statistic}")
    logging.info(f"p-value: {p_value}")

    # p-value < 0.05 means that the two degree sequences are significantly different.
    return statistic, p_value
