import rdflib
import random
import logging
import requests
from datetime import datetime
from rdflib.plugins.sparql import prepareQuery
from SPARQLWrapper import SPARQLWrapper, TURTLE, XML
from rdflib import Graph, ConjunctiveGraph, Namespace, URIRef, Literal

random.seed(42)
logging.getLogger().setLevel(logging.INFO)


def convert_trig_to_turtle(trig_file_path: str, turtle_file_path: str) -> None:
    """
    Convert a TriG file to a Turtle file.

    Args:
        trig_file_path (str): The path to the TriG file.
        turtle_file_path (str): The path to the Turtle file.
    """
    # create a ConjunctiveGraph for handling TriG (which can contain multiple graphs)
    g = ConjunctiveGraph()
    g.parse(trig_file_path, format="trig")

    single_graph = Graph()
    for s, p, o, _ in g.quads():
        single_graph.add((s, p, o))

    turtle_data = single_graph.serialize(format="turtle")

    with open(turtle_file_path, "w", encoding="utf-8") as file:
        file.write(turtle_data)


def convert_turtle_to_trig(turtle_file, trig_file, graph_uri=None):
    """
    Convert a Turtle file to TriG format.

    Args:
        turtle_file (str): Path to input Turtle file
        trig_file (str): Path to output TriG file
        graph_uri (str, optional): URI for the named graph. If None, uses default graph.
    """
    dataset = ConjunctiveGraph()

    g = Graph()
    g.parse(turtle_file, format="turtle")

    if graph_uri:
        named_graph = dataset.get_context(graph_uri)
        for triple in g:
            named_graph.add(triple)
    else:
        for triple in g:
            dataset.add(triple)

    dataset.serialize(destination=trig_file, format="trig")
    logging.info(f"Converted {turtle_file} to {trig_file}")


def convert_ntriples_to_turtle(input_file: str, output_file: str) -> None:
    """
    Convert an N-Triples file to Turtle format

    Args:
        input_file: Path to the input N-Triples file
        output_file: Path where the output Turtle file will be saved
    """
    g = Graph()
    is_gzipped = check_file_gzipped(input_file)

    start_time = datetime.now()
    if is_gzipped:

        logging.info("Detected gzipped file, decompressing...")
        with gzip.open(input_file, "rt", encoding="utf-8") as f:
            g.parse(data=f.read(), format="nt")
    else:
        g.parse(input_file, format="nt")

    end_time = datetime.now()
    logging.info(
        f"Parsed {len(g)} triples from {input_file} and it took {end_time - start_time}"
    )
    turtle_data = g.serialize(format="turtle")

    with open(output_file, "w", encoding="utf-8") as f:
        if isinstance(turtle_data, bytes):
            f.write(turtle_data.decode("utf-8"))
        else:
            f.write(turtle_data)

    logging.info(f"Conversion complete. Turtle file saved to {output_file}")


def check_file_gzipped(file_path: str) -> bool:
    """
    Check if a file is gzipped

    Args:
        file_path (str): The path to the file to check

    Returns:
        bool: True if the file is gzipped, False otherwise
    """
    is_gzipped = False
    try:
        with open(file_path, "rb") as test_f:
            magic_bytes = test_f.read(2)
            if magic_bytes == b"\x1f\x8b":  # gzip magic number
                is_gzipped = True
    except Exception as e:
        logging.error(f"Error checking file type: {e}")
        raise Exception(f"Error checking file type: {e}")

    return is_gzipped


def validate_sparql_query(query: str) -> bool:
    """
    Validate a SPARQL query if it is syntactically correct

    Args:
        query (str): The SPARQL query to validate

    Returns:
        bool: True if the query is syntactically correct, False otherwise
    """
    try:
        prepareQuery(query)
        return True
    except Exception as e:
        logging.error(f"Invalid SPARQL syntax: {e}")
        return False


def check_sparql_endpoint(endpoint_uri: str) -> bool:
    """
    Check if the SPARQL endpoint is accessible.

    Args:
        endpoint_uri (str): The URI of the SPARQL endpoint.

    Returns:
        bool: True if the endpoint is accessible, False otherwise.
        str: The endpoint URI if accessible, None otherwise.
    """
    try:
        test_query = "SELECT * WHERE { ?s ?p ?o } LIMIT 1"
        response = requests.get(
            endpoint_uri,
            params={"query": test_query, "format": "json"},
            headers={"Accept": "application/sparql-results+json"},
        )
        if response.status_code != 200:
            logging.error(
                f"SPARQL endpoint not accessible (status code: {response.status_code})"
            )
            return False
        return True
    except requests.exceptions.RequestException as e:
        logging.error(f"Cannot access SPARQL endpoint: {e}")
        return False


def check_endpoint_type(endpoint_uri: str) -> bool:
    """
    Check if the SPARQL endpoint is Qlever, Virtuoso or SPARQL (by default)

    Args:
        endpoint_uri (str): The URI of the SPARQL endpoint.

    Returns:
        bool: True if the endpoint is accessible, False otherwise.
    """

    endpoint_type = None
    try:
        g = rdflib.Graph()
        query = g.query(f"""
            PREFIX ql: <http://qlever.cs.uni-freiburg.de/ql#>

            SELECT *
            WHERE {{
            SERVICE <{endpoint_uri}> {{
                ?s ?p ?o .
                OPTIONAL {{ ?text ql:contains-word "test" }} 
            }}
            }}
            LIMIT 1
            """)
        result = list(query)
        endpoint_type = "qlever"
    except Exception as e:
        logging.error(f"QLever query test failed: {e}")

    # reference: https://stackoverflow.com/questions/18602243/sparql-calculating-the-difference-between-two-date
    virtuoso_queries = [
        """
        PREFIX bif: <http://www.openlinksw.com/schemas/bif#>

        SELECT ?s ?o 
        WHERE { 
            ?s ?p ?o . 
            ?o bif:contains "test" . 
        } 
        LIMIT 1
        """,
        """
        PREFIX bif: <http://www.openlinksw.com/schemas/bif#>

        SELECT ?version 
        WHERE { 
            BIND(bif:sys_stat("st_dbms_name") AS ?version)
        }
        """,
    ]
    virtuoso_results = []
    for i, query in enumerate(virtuoso_queries):
        try:
            response = requests.get(
                endpoint_uri,
                params={"query": query},
                timeout=30,
                headers={"Accept": "application/sparql-results+json"},
            )
            virtuoso_results.append(
                response.status_code == 200 and "Yasgui" not in response.text
            )
        except Exception as e:
            virtuoso_results.append(False)
            logging.error(f"Virtuoso query {i+1} failed: {e}")

    all_virtuoso_queries_passed = all(virtuoso_results)
    if all_virtuoso_queries_passed:
        # TODO: set it to virtuoso, but for some endpoints it is not working
        endpoint_type = "virtuoso"

    # if the endpoint fails the header and query syntax check, it is not Qlever
    if endpoint_type is None:
        logging.info(
            "Endpoint type is neither Qlever nor Virtuoso, defaulting to SPARQL"
        )
        return "sparql"
    return endpoint_type


def get_topk_graphs(
    endpoint_uri: str, topk: int = 10, pick_graphs_from_tail: bool = False
) -> list[str]:
    """
    Get the topk graphs from the SPARQL endpoint

    Args:
        endpoint_uri (str): The URI of the SPARQL endpoint.
        topk (int): The number of graphs to return.

    Returns:
        list[str]: The list of topk graphs.
    """
    test_query = f"""
    SELECT ?graph (COUNT(*) as ?tripletCount)
    WHERE {{ 
        GRAPH ?graph {{
            ?subject ?predicate ?object .
        }}
        FILTER(STRSTARTS(STR(?graph), "http"))
    }} 
    GROUP BY ?graph
    ORDER BY DESC(?tripletCount)
    LIMIT {topk}
    """
    response = requests.get(
        endpoint_uri,
        params={"query": test_query, "format": "json"},
        headers={"Accept": "application/sparql-results+json"},
    )
    top20_result_bindings = response.json()["results"]["bindings"]
    if len(top20_result_bindings) == 0:
        logging.error("No graphs found in the SPARQL endpoint")
        return []

    graph_uris_with_count = [
        (_["graph"]["value"], int(_["tripletCount"]["value"]))
        for _ in top20_result_bindings
    ]

    if pick_graphs_from_tail:
        # get all the graphs which were not selected in the previous query
        test_offset_query = f"""
        SELECT ?graph (COUNT(*) as ?tripletCount)
        WHERE {{
            GRAPH ?graph {{
                ?subject ?predicate ?object .
            }}
            FILTER(STRSTARTS(STR(?graph), "http"))
        }}
        GROUP BY ?graph
        ORDER BY DESC(?tripletCount)
        OFFSET {topk}
        """
        response = requests.get(
            endpoint_uri,
            params={"query": test_offset_query, "format": "json"},
            headers={"Accept": "application/sparql-results+json"},
        )
        result_bindings = response.json()["results"]["bindings"]
        tail_graph_count = [
            (_["graph"]["value"], int(_["tripletCount"]["value"]))
            for _ in result_bindings
        ]
        selected_tail_graphs = random.sample(tail_graph_count, topk)
        logging.info(
            f"Selected {len(selected_tail_graphs)} tail graphs from the SPARQL endpoint"
        )
        graph_uris_with_count.extend(selected_tail_graphs)

    logging.info(
        f"Found {sum([_[1] for _ in graph_uris_with_count])} triplets for {topk if not pick_graphs_from_tail else topk * 2} graphs"
    )
    return [graph_uri for graph_uri, _ in graph_uris_with_count]


def make_test_dbpedia_dump(endpoint_uri: str, sparql_query: str, filename: str):
    """
    Make a test DBpedia turtle dump from the SPARQL endpoint

    Args:
        endpoint_uri (str): The URI of the SPARQL endpoint.
    """
    if format_type not in ["turtle"]:
        raise ValueError(
            "Format type must be either turtle as it is suported only downstream"
        )

    sparql = SPARQLWrapper(endpoint_uri)
    sparql.setQuery(sparql_query)
    sparql.setReturnFormat(TURTLE)

    results = sparql.query().convert()
    # check if the query is more than 1000 characters
    if len(results) > 1000:
        logging.info(f"Query completed. Found {len(results)} results.")
    else:
        logging.error(
            "Potential issue with the query, size returned might be too small."
        )

    logging.info(f"Created RDF graph with {len(g)} triples.")
    with open(filename, "w", encoding="utf-8") as f:
        f.write(results.decode("utf-8"))
    logging.info(f"RDF graph saved to {filename}")
