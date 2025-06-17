import rdflib
import logging
from scipy import stats
from datetime import datetime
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
    predicates = [str(row[0]) for row in results if "openlinksw" not in str(row[0])]
    return predicates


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
    
    return predicates


def get_predicates_with_counts(graph: rdflib.Graph, debug: bool = False):
    """
    Calculating SPARQL queries for predicate with counts.
    """
    start_time = datetime.now()
    
    query = """
    SELECT ?predicate (COUNT(?predicate) as ?count) WHERE {
        ?subject ?predicate ?object .
    }
    GROUP BY ?predicate
    ORDER BY DESC(?count)
    """
    
    results = graph.query(query)
    predicates = dict()
    
    for row in results:
        predicates[str(row[0])] = int(row[1])
        if debug:
            logging.info(f"  {row[0]}: {int(row[1])} occurrences")
    
    end_time = datetime.now()
    logging.info(f"Time taken: {end_time - start_time}")
    
    return predicates


def scipy_mann_whitney_basic(degree_sequence_1: list[int], degree_sequence_2: list[int]):
    """
    Use the SciPy library to perform a Mann-Whitney U test on two degree sequences.

    Reference: https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.mannwhitneyu.html
    """
    logging.info(f"Network 1 size: {len(degree_sequence_1)} nodes")
    logging.info(f"Network 2 size: {len(degree_sequence_2)} nodes")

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
