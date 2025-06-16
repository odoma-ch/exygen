import os
import logging
import argparse
from tqdm import tqdm
from rdflib import Graph
from rdflib import URIRef
from datetime import datetime
from multiprocessing import Pool
from rdflib.plugins.stores import sparqlstore

from methods import (
    get_neighbors,
    get_neighbors_based_on_semantics,
    get_degree_of_nodes,
    triples_to_turtle,
    get_graph_and_store,
    get_random_nodes,
    get_model,
)
from const import DEPTH, SELECTIVELY_CHOOSE_BY_DEGREE, SELECTIVELY_CHOOSE_BY_SIMILARITY


if SELECTIVELY_CHOOSE_BY_SIMILARITY:
    tokenizer, model, device_type = get_model()
    logging.info(f"Embedding model loaded")


def run_sample_for_node(node: URIRef, g: Graph, store: sparqlstore.SPARQLStore):
    logging.info(f"Node {node} with type: {type(node)} is starting")
    walks = set()
    walks.add(node)
    local_sample = []

    for i in range(DEPTH):
        walks_copy = list(walks.copy())
        logging.info(f"\nUpdated walks: {len(walks_copy)} with depth: {i}\n")

        for node_index in tqdm(range(len(walks_copy))):
            node = walks_copy[node_index]
            neighbors = get_neighbors(node, store)
            logging.info(f"Node {node} has {len(neighbors)} neighbors")

            if len(neighbors) > 0:
                walks.remove(node)
                local_sample.extend(neighbors)

                if SELECTIVELY_CHOOSE_BY_DEGREE:
                    # top_n = 15
                    selected_neighbors_for_walk = get_degree_of_nodes(
                        neighbors, store, top_n=15
                    )
                    for n in selected_neighbors_for_walk:
                        walks.add(n)
                elif SELECTIVELY_CHOOSE_BY_SIMILARITY:
                    logging.info(
                        f"Selecting neighbors based on similarity for node {node}"
                    )
                    selected_neighbors_for_walk = get_neighbors_based_on_semantics(
                        node, neighbors, tokenizer, model, store, device_type
                    )
                    for n in selected_neighbors_for_walk:
                        walks.add(n)
                else:
                    # make every subject and object a node for starting the next walk
                    for n in neighbors:
                        if isinstance(n[0], URIRef):
                            walks.add(n[0])
                        if isinstance(n[2], URIRef):
                            walks.add(n[2])

    logging.info(
        f"Node {node} exploration has finished with sample size at: {len(local_sample)}"
    )
    return local_sample


if __name__ == "__main__":
    process_start_time = datetime.now()

    parser = argparse.ArgumentParser()
    parser.add_argument("--output_filename", help="Name of the output file")
    parser.add_argument(
        "--num_nodes", help="Number of nodes to sample", type=int, default=10
    )
    parser.add_argument("--endpoint", help="Endpoint of the graph")

    args = parser.parse_args()

    g, store = get_graph_and_store(args.endpoint)
    logging.info(f"Graph and store loaded")
    random_nodes = get_random_nodes(g, num_nodes=args.num_nodes)

    # Combine results from all processes
    representative_sample_found = []

    if SELECTIVELY_CHOOSE_BY_SIMILARITY:
        for node in random_nodes:
            representative_sample_found.extend(run_sample_for_node(node, g, store))
    else:
        with Pool(len(random_nodes)) as p:
            results = p.starmap(
                run_sample_for_node, [(_node, g, store) for _node in random_nodes]
            )

        logging.info(f"Local results have been collected")
        for result in results:
            representative_sample_found.extend(result)
        del results

    process_end_time = datetime.now()
    logging.info(
        f"Time taken to get random nodes: {process_end_time - process_start_time}"
    )

    start_time = datetime.now()
    logging.info(f"Total number of triples found: {len(representative_sample_found)}")
    script_dir = os.path.dirname(os.path.abspath(__file__))
    triples_to_turtle(
        representative_sample_found, f"{script_dir}/{args.output_filename}"
    )
    end_time = datetime.now()
    logging.info(
        f"Time taken to save the representative sample: {end_time - start_time}"
    )
