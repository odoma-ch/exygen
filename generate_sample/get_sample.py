import os
import math
import time
import random
import logging
import argparse
import numpy as np
from tqdm import tqdm
from rdflib import Graph
from datetime import datetime
from collections import Counter
from rdflib import URIRef, BNode
from multiprocessing import Pool, Manager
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


def run_sample_for_node(node: URIRef, g: Graph, store: sparqlstore.SPARQLStore, top_n: int, offset: int, cache_results: dict):
    logging.info(f"Node {node} with type: {type(node)} is starting")
    walks = set()
    walks.add(node)
    local_sample = []

    for i in range(DEPTH):
        walks_copy = list(walks.copy())
        logging.info(f"\nUpdated walks: {len(walks_copy)} with depth: {i}\n")

        for node_index in tqdm(
            range(len(walks_copy)), desc=f"Depth {i} for node {str(node)}"
        ):
            node = walks_copy[node_index]
            neighbors = None

            node_data = cache_results.get(node, {})
            if "neighbors" not in node_data:
                neighbors = get_neighbors(node, store)
                node_data["neighbors"] = neighbors
                cache_results[node] = node_data
            else:
                logging.info(f"Using cached neighbors for node {node}")
                neighbors = node_data["neighbors"]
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
                        top_n=top_n,
                        offset=offset,
                        sample_not_high_degree=True,
                    )
                    for n in selected_neighbors_for_walk:
                        walks.add(n)
                elif SELECTIVELY_CHOOSE_BY_SIMILARITY:
                    logging.info(f"Selecting neighbors based on similarity for node {node}")
                    nodes_for_embeddings = set()

                    if HYBRID_SEMANTIC_AND_DEGREE:
                        if "degree_nodes" not in node_data:
                            nodes_for_embeddings = get_degree_of_nodes(neighbors, store, top_n=top_n, offset=offset, return_all=True)
                            node_data["degree_nodes"] = nodes_for_embeddings
                            cache_results[node] = node_data
                        else:
                            logging.info(f"Using cached degree nodes for node {node}")
                            nodes_for_embeddings = node_data["degree_nodes"]

                            weights_for_degree_nodes = get_predicates_weights(
                                [_[1] for _ in local_sample], [_[1] for _ in nodes_for_embeddings]
                            )
                            # select 75% of the neighbors based on the weights of what has already been sampled
                            selected_indices_for_walk = np.random.choice(
                                len(nodes_for_embeddings),
                                size=int(len(nodes_for_embeddings) * 0.75),
                                replace=False,
                                p=weights_for_degree_nodes,
                            )
                            nodes_for_embeddings = [nodes_for_embeddings[i] for i in selected_indices_for_walk]
                    else:
                        for n in neighbors:
                            if isinstance(n[0], (URIRef, BNode)) and n[0] != node:
                                nodes_for_embeddings.add(n[0])
                            if isinstance(n[2], (URIRef, BNode)) and n[2] != node:
                                nodes_for_embeddings.add(n[2])

                    selected_neighbors_for_walk = get_neighbors_based_on_semantics(
                        node,
                        [_ for _ in nodes_for_embeddings][:30] + [_ for _ in nodes_for_embeddings][-30:],
                        tokenizer,
                        model,
                        store,
                        device_type
                    )
                    for n in selected_neighbors_for_walk:
                        walks.add(n)
                else:
                    # make every subject and object a node for starting the next walk   
                    for n in neighbors:
                        if isinstance(n[0], (URIRef, BNode)):
                            walks.add(n[0])
                        if isinstance(n[2], (URIRef, BNode)):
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
        "--num_nodes", help="Number of nodes to sample (as an initial point for exploration)", type=int, default=10
    )
    # default is 10, which is the number of nodes in the batch (for num of batches = 1 by default)
    parser.add_argument(
        "--batch_size", help="Size of the batch for each random process", type=int, default=10
    )
    parser.add_argument("--query_type", help="Type of query to run to sample initial nodes (random, less_random)", type=str, default="random")
    parser.add_argument('--check_for_initial_similarity', action="store_true", help="Enable similarity check on initial random nodes")

    parser.add_argument("--top_n", help="Return the top-n results of the SPARQL query", type=int, default=15)
    parser.add_argument("--offset", help="Number of nodes which can be batched in a single SPARQL query", type=int, default=10)

    parser.add_argument("--lower_delay", help="Lower delay for the delay between batches", type=float, default=1.0)
    parser.add_argument("--upper_delay", help="Upper delay for the delay between batches", type=float, default=2.0)
    
    parser.add_argument("--debug", type=str, choices=["true", "false"], default="false")
    parser.add_argument("--endpoint", help="Endpoint of the graph")
    args = parser.parse_args()

    g, store = get_graph_and_store(args.endpoint)
    logging.info("Graph and store loaded")

    top_n = args.top_n
    offset = args.offset
    query_type = args.query_type
    check_for_initial_similarity = args.check_for_initial_similarity
    logging.info(f"For getting the initial random nodes, we will check for similarity: {check_for_initial_similarity}")
    random_nodes = get_random_nodes(
        g, num_nodes=args.num_nodes, 
        use_better_query=True if query_type == "random" else False,
        check_for_similarity=check_for_initial_similarity
    )

    representative_sample_found = []
    batch_size = args.batch_size

    # calculate the number of batches and process them in parallel
    num_batches = math.ceil(len(random_nodes) / batch_size)
    logging.info(
        f"Processing {len(random_nodes)} nodes in {num_batches} batches of {batch_size}"
    )

    with Manager() as manager:
        cache_results = manager.dict()
        with Pool(batch_size) as p:
            for batch_num in range(num_batches):
                start_idx = batch_num * batch_size
                end_idx = min((batch_num + 1) * batch_size, len(random_nodes))
                batch_nodes = random_nodes[start_idx:end_idx]

                logging.info(
                    f"Processing batch {batch_num + 1}/{num_batches} with {len(batch_nodes)} nodes"
                )

                results = p.starmap(
                    run_sample_for_node, [(_node, g, store, top_n, offset,cache_results) for _node in batch_nodes]
                )

                logging.info(f"Local results have been collected for batch {batch_num + 1}")
                time.sleep(random.uniform(args.lower_delay, args.upper_delay))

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
