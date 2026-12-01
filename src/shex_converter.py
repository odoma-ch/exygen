import os
import re
import gzip
import rdflib
import logging
import requests
import tldextract
from tqdm import tqdm
from collections import defaultdict

from datetime import datetime
from rdflib import Namespace, URIRef, Graph
from urllib.parse import urldefrag, urlparse

from src.shex_printer import dict_to_shex_str
from src.sparql_queries import OPTIMIZED_SPARQL_QUERY_GET_CLASS_PROPERTY_DATATYPE

from dotenv import load_dotenv

load_dotenv()

logging.getLogger().setLevel(logging.INFO)


def get_domain_prefix(uri: str) -> str:
    """
    Get the domain prefix (first two characters) of a URI

    Args:
        uri: The URI to get the domain prefix for

    Returns:
        The domain prefix
    """
    parsed_uri = urlparse(uri)
    netloc = parsed_uri.path
    parts = netloc.split("/")
    if len(parts) >= 2:
        prefix_parts = "".join([_[0] for _ in parts[:-1] if _]).upper()
        return prefix_parts + ":" + parts[-1] if prefix_parts else f":{parts[-1]}"
    return f":{netloc[-1]}" if len(netloc) > 0 else ""


def get_appropriate_namespace(graph: rdflib.Graph, uri_base: str) -> rdflib.Namespace:
    """
    Get appropriate namespace for a given URI and bind it to the graph

    Args:
        graph: The RDF graph
        uri_base: The URI to get the appropriate namespace for

    Returns:
        A tuple containing the namespace and the namespace key
    """
    if "#" in uri_base:
        uri_base = uri_base.split("#")[0]

    namespace_key = get_domain_prefix(uri_base)
    base_domain_name = tldextract.extract(uri_base).domain.lower()
    namespace = Namespace(uri_base + "#")
    if namespace_key:
        graph.bind(f"{base_domain_name}{namespace_key}", namespace)
    else:
        graph.bind(base_domain_name, namespace)
    return namespace, namespace_key


def check_uri_and_shorten(
    uri_: rdflib.URIRef, namespaces_list: list[str], graph: rdflib.Graph
) -> rdflib.URIRef:
    """
    Check if the URI is already in the namespace and shorten it if it is

    Args:
        uri_: The URI to check
        namespaces_list: The list of namespaces
        graph: The RDF graph

    Returns:
        The shortened URI
    """
    uri_short = uri_.n3(graph.namespace_manager)
    uri_with_hash = f"{uri_}#"
    if len(uri_short) >= len(uri_):
        if uri_with_hash in namespaces_list:
            return [_[0] for _ in graph.namespaces() if _[1] == URIRef(uri_with_hash)][
                0
            ]
        else:
            # add the URI in the namepsace and return the shortened URI
            _, k = get_appropriate_namespace(graph, uri_with_hash)
            return k

    if "#" in uri_ and uri_short.count(":") >= 2:
        short_parts = uri_short.split(":")
        uri_prefix = "".join([_[0] for _ in short_parts[:-1]])
        uri_short = f"{uri_prefix}:{short_parts[-1]}"
        graph.bind(uri_prefix, f"{uri_.split("#")[0]}#")

    return uri_short


def merge_tuples_by_first_value(data: dict) -> dict:
    """
    Merge tuples by first value

    Args:
        data: The dictionary to merge

    Returns:
        A dictionary of merged tuples
    """
    result = {}
    classes = [_ for _ in data.keys()]

    for key, tuples_list in data.items():
        grouped = defaultdict(list)
        for first_val, second_val in tuples_list:
            grouped[first_val].append(second_val)

        result.setdefault(key, [])
        for first_val, second_vals in grouped.items():
            if len(second_vals) > 1:
                result[key].append(
                    (first_val, "(" + " OR ".join(second_vals + ["IRI"]) + ")")
                )
            else:
                if second_vals[0].replace("@", "") in classes:
                    result[key].append((first_val, "(" + second_vals[0] + " OR IRI)"))
                else:
                    result[key].append((first_val, second_vals[0]))

    return result


def create_class_property_dict(graph: rdflib.Graph, triples_list: list) -> dict:
    """
    Create a dictionary of classes and properties from a list of triples

    Args:
        graph: The RDF graph
        triples_list: The list of triples

    Returns:
        A dictionary of classes and properties
    """
    result = {}
    # get list of all namespace uris
    namespace_urls = [str(_[1]) for _ in list(graph.namespaces())]

    for triple in triples_list:
        if triple.count(None) == 1:
            continue

        class_uri, property_uri, datatype_uri = triple
        class_short = check_uri_and_shorten(class_uri, namespace_urls, graph)
        if class_short.startswith(":"):
            logging.warning(
                f"Class short starts with colon: {class_uri}, {class_short}"
            )
            continue

        if all(u is None for u in [property_uri, datatype_uri]):
            if class_short not in result:
                result[class_short] = []
            continue

        property_short = check_uri_and_shorten(property_uri, namespace_urls, graph)
        datatype_short = check_uri_and_shorten(datatype_uri, namespace_urls, graph)

        prop_dt_pair = (property_short, datatype_short)
        if class_short not in result:
            result[class_short] = []

        if prop_dt_pair not in result[class_short]:
            result[class_short].append(prop_dt_pair)

    # add @ to the datatype if it is a built-in datatype (according to shex)
    for c_ in result:
        prop_type_tuples = result[c_]
        result[c_] = [
            (prop, f"@{type_}") if type_ in result else (prop, type_)
            for prop, type_ in prop_type_tuples
        ]

    result = merge_tuples_by_first_value(result)

    return result


def extract_shex_from_void(void_file: str, verbose: bool = False) -> tuple[dict, set]:
    """
    Extracts the class and property information from a VOID file and returns a dictionary of classes and properties.

    Args:
        void_file: The path to the VOID file
        verbose: Whether to print verbose output

    Returns:
        A tuple containing the class and property dictionary, the additional information, and the namespaces list
    """
    g = Graph()
    # takes directly intp account the content of the file as well if supplied with a string
    g.parse(void_file, format="turtle")

    used_namespaces = set()
    # Iterate through all triples in the graph
    for s, p, o in g:
        # For each URI in the triple, add its namespace
        for uri in [s, p, o]:
            if isinstance(uri, rdflib.term.URIRef):
                # Get the namespace part (everything before the last # or /)
                namespace, _ = urldefrag(uri)
                if "#" in str(uri):
                    namespace = str(namespace) + "#"
                elif str(uri).rstrip("/") != str(namespace):
                    namespace = str(namespace) + "/"
                used_namespaces.add(namespace)

    # Get the prefixes for the used namespaces
    used_prefixes = {}
    for prefix, namespace in g.namespaces():
        if str(namespace) in used_namespaces:
            used_prefixes[prefix] = namespace

    sparql_query = ""
    for prefix, namespace in used_prefixes.items():
        sparql_query += f"PREFIX {prefix}:     <{namespace}>\n"

    # get all the class, property, datatype and object partitions
    sparql_query += OPTIMIZED_SPARQL_QUERY_GET_CLASS_PROPERTY_DATATYPE
    results = g.query(sparql_query)

    void_uris = set()
    for quadruple in results:
        for _ in quadruple:
            if isinstance(_, URIRef):
                void_uris.add(_.split("#")[0] + "#")

    existing_uris = set([str(_[1]) for _ in g.namespaces()])
    non_intersection = void_uris - existing_uris

    if verbose:
        logging.info(f"Non-intersection URIs in the VoID triples: {non_intersection}")
    for _ in non_intersection:
        get_appropriate_namespace(g, _)

    triples_list = [
        (row[0], row[1], row[2]) if row[3] is None else (row[0], row[1], row[3])
        for row in results
    ]
    triples_list = [(s, p, o) for s, p, o in triples_list if s != o]
    class_property_dict = create_class_property_dict(g, triples_list)

    # if needed, use tldextract to get the domain name
    additional_information = set(
        [
            " ".join(
                [
                    row[0]
                    .n3(g.namespace_manager)
                    .replace(">", "")
                    .split(":")[-1]
                    .split("/")[-1],
                    row[1]
                    .n3(g.namespace_manager)
                    .replace(">", "")
                    .split(":")[-1]
                    .split("/")[-1],
                    row[3]
                    .n3(g.namespace_manager)
                    .replace(">", "")
                    .split(":")[-1]
                    .split("/")[-1],
                ]
            )
            for row in results
            if ((row[2] is None) and (row[0] != row[3]) and (row[3] is not None))
        ]
    )

    # remove the namespaces that are not used in the class_property_dict
    total_namespaces = list(g.namespaces())
    required_namespaces = [
        _ for _ in total_namespaces if _[0] in str(class_property_dict)
    ]
    return class_property_dict, additional_information, required_namespaces


if __name__ == "__main__":
    VERBOSE_FLAG = True if os.getenv("VERBOSE_FLAG") == "True" else False
    current_dir = os.getcwd()
    class_property_dict, additional_information, namespaces_list = (
        extract_shex_from_void("/tmp/void-gesis.ttl", verbose=VERBOSE_FLAG)
    )
    if VERBOSE_FLAG:
        logging.info(class_property_dict)
        logging.info(additional_information)

    print("\nClass and Property Information:\n")
    print(
        dict_to_shex_str(
            class_property_dict,
            namespaces_list,
            with_prefixes=True,
            save_shex_to_file=True,
        )
    )

    if VERBOSE_FLAG:
        print("\nAdditional Information:\n")
        for _ in additional_information:
            print(f"- {_}")
