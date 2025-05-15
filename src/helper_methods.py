import logging
import requests
from datetime import datetime
from rdflib import Graph, ConjunctiveGraph
from rdflib.plugins.sparql import prepareQuery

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
