import os
import math
import time
import random
import logging
import argparse
import numpy as np
from tqdm import tqdm
from rdflib import Graph
from rdflib import URIRef
from datetime import datetime
from collections import Counter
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
from const import (
    DEPTH,
    SELECTIVELY_CHOOSE_BY_DEGREE,
    SELECTIVELY_CHOOSE_BY_SIMILARITY,
    CHOOSE_BY_WEIGHTS,
    HYBRID_SEMANTIC_AND_DEGREE,
)


if SELECTIVELY_CHOOSE_BY_SIMILARITY:
    tokenizer, model, device_type = get_model()
    logging.info(f"Embedding model loaded")


def get_predicates_weights(
    predicates_already_sampled: list, predicates_of_neighbors: list
):
    count_predicates_already_sampled = Counter(predicates_already_sampled)
    neighbors_weights = [
        1
        - (count_predicates_already_sampled.get(_, 0) / len(predicates_already_sampled))
        for _ in predicates_of_neighbors
    ]
    # normalise the weight for numpy usecase
    neighbors_weights = [w / sum(neighbors_weights) for w in neighbors_weights]
    return neighbors_weights


def run_sample_for_node(node: URIRef, g: Graph, store: sparqlstore.SPARQLStore):
    logging.info(f"Node {node} with type: {type(node)} is starting")
    walks = set()
    walks.add(node)
    local_sample = []
    neighbors_cache = dict()

    for i in range(DEPTH):
        walks_copy = list(walks.copy())
        logging.info(f"\nUpdated walks: {len(walks_copy)} with depth: {i}\n")

        for node_index in tqdm(
            range(len(walks_copy)), desc=f"Depth {i} for node {str(node)}"
        ):
            node = walks_copy[node_index]
            neighbors = None
            if node not in neighbors_cache:
                neighbors = get_neighbors(node, store)
                neighbors_cache[node] = neighbors
            else:
                neighbors = neighbors_cache[node]
            logging.info(f"Node {node} has {len(neighbors)} neighbors")

            if len(neighbors) > 0:
                walks.remove(node)
                local_sample.extend(neighbors)

                if CHOOSE_BY_WEIGHTS:
                    weights = get_predicates_weights(
                        [_[1] for _ in local_sample], [_[1] for _ in neighbors]
                    )
                    # select 75% of the neighbors based on the weights of what has already been sampled
                    selected_indices_for_walk = np.random.choice(
                        len(neighbors),
                        size=int(len(neighbors) * 0.75),
                        replace=False,
                        p=weights,
                    )
                    neighbors = [neighbors[i] for i in selected_indices_for_walk]

                if SELECTIVELY_CHOOSE_BY_DEGREE:
                    # top_n = 15
                    selected_neighbors_for_walk = get_degree_of_nodes(
                        neighbors,
                        store,
                        top_n=15,
                        offset=10,
                        sample_not_high_degree=True,
                    )
                    for n in selected_neighbors_for_walk:
                        walks.add(n)
                elif SELECTIVELY_CHOOSE_BY_SIMILARITY:
                    logging.info(
                        f"Selecting neighbors based on similarity for node {node}"
                    )
                    selected_neighbors_for_walk = get_neighbors_based_on_semantics(
                        node,
                        neighbors,
                        tokenizer,
                        model,
                        store,
                        device_type,
                        hybrid_degree_mode=HYBRID_SEMANTIC_AND_DEGREE,
                    )
                    for n in selected_neighbors_for_walk:
                        walks.add(n)
                else:
                    # make every subject and object a node for starting the next walk
                    neighbors = random.sample(neighbors, min(len(neighbors), 1000))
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

    representative_sample_found = []
    batch_size = 5

    # Calculate number of batches
    num_batches = math.ceil(len(random_nodes) / batch_size)
    logging.info(
        f"Processing {len(random_nodes)} nodes in {num_batches} batches of {batch_size}"
    )

    # Process each batch
    for batch_num in range(num_batches):
        start_idx = batch_num * batch_size
        end_idx = min((batch_num + 1) * batch_size, len(random_nodes))
        batch_nodes = random_nodes[start_idx:end_idx]

        logging.info(
            f"Processing batch {batch_num + 1}/{num_batches} with {len(batch_nodes)} nodes"
        )

        with Pool(len(batch_nodes)) as p:
            results = p.starmap(
                run_sample_for_node, [(_node, g, store) for _node in batch_nodes]
            )

        logging.info(f"Local results have been collected for batch {batch_num + 1}")
        time.sleep(random.uniform(1.0, 2.0))

        for result in results:
            representative_sample_found.extend(result)

        del results

    logging.info(
        f"All batches completed. Total samples: {len(representative_sample_found)}"
    )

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

    1, 667, 245
