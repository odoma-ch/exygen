import os
import math
import time
import json
import rdflib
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

# import const
try:
    from .methods import (
        get_neighbors,
        get_neighbors_based_on_semantics,
        get_degree_of_nodes,
        triples_to_turtle,
        get_graph_and_store,
        get_random_nodes,
        get_model,
    )
except ImportError:
    # Fallback for when running as a script from the directory
    from methods import (
        get_neighbors,
        get_neighbors_based_on_semantics,
        get_degree_of_nodes,
        triples_to_turtle,
        get_graph_and_store,
        get_random_nodes,
        get_model,
    )


get_bool = lambda x: True if os.getenv(x) == "True" else False

SELECTIVELY_CHOOSE_BY_DEGREE = get_bool("SELECTIVELY_CHOOSE_BY_DEGREE")
SELECTIVELY_CHOOSE_BY_SIMILARITY = get_bool("SELECTIVELY_CHOOSE_BY_SIMILARITY")
CHOOSE_BY_WEIGHTS = get_bool("CHOOSE_BY_WEIGHTS")
HYBRID_SEMANTIC_AND_DEGREE = get_bool("HYBRID_SEMANTIC_AND_DEGREE")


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


def run_sample_for_node(
    node: URIRef,
    g: Graph,
    store: sparqlstore.SPARQLStore,
    top_n: int,
    offset: int,
    cache_results: dict,
    representative_sample: list,
    depth: int,
    prune_percentage: float,
    similarity_threshold: float,
    sample_low_degree_nodes: bool,
    max_neighbors: int = None,
) -> None:
    logging.info(f"Node {node} with type: {type(node)} is starting")
    walks = set()
    walks.add(node)

    for i in range(depth):
        walks_copy = list(walks.copy())
        logging.info(f"\nUpdated walks: {len(walks_copy)} with depth: {i}\n")

        for node_index in tqdm(
            range(len(walks_copy)), desc=f"Depth {i} for node {str(node)}"
        ):
            node = walks_copy[node_index]
            neighbors = None

            node_data = cache_results.get(node, {})
            if "neighbors" not in node_data:
                logging.info(f"Fetching neighbors for node {node}...")
                neighbors = get_neighbors(node, store, max_neighbors=max_neighbors)
                node_data["neighbors"] = neighbors
                cache_results[node] = node_data
                limit_msg = (
                    f" (limited to {max_neighbors})"
                    if max_neighbors and len(neighbors) == max_neighbors
                    else ""
                )
                logging.info(f"✓ Fetched {len(neighbors)} neighbors{limit_msg}")
            else:
                logging.info(f"Using cached neighbors for node {node}")
                neighbors = node_data["neighbors"]
            logging.info(f"Node {node} has {len(neighbors)} neighbors")

            if len(neighbors) > 0:
                walks.remove(node)
                representative_sample.extend(neighbors)

                if CHOOSE_BY_WEIGHTS:
                    logging.info(
                        f"Computing predicate weights for {len(neighbors)} neighbors..."
                    )
                    weights = get_predicates_weights(
                        [_[1] for _ in representative_sample], [_[1] for _ in neighbors]
                    )
                    # select 1-prune_percentage% of the neighbors based on the weights of what has already been sampled
                    sorted_indices = np.argsort(weights)[::-1]
                    selected_indices_for_walk = sorted_indices[
                        : int(len(neighbors) * (1 - prune_percentage))
                    ]
                    neighbors = [neighbors[i] for i in selected_indices_for_walk]
                    logging.info(
                        f"✓ Pruned to {len(neighbors)} neighbors ({(1-prune_percentage)*100:.0f}% kept)"
                    )

                if SELECTIVELY_CHOOSE_BY_DEGREE:
                    # top_n = 15
                    selected_neighbors_for_walk = get_degree_of_nodes(
                        neighbors,
                        store,
                        offset=offset,
                    )
                    selected_neighbors_for_walk = (
                        [_ for _ in selected_neighbors_for_walk[:top_n]]
                        + [_ for _ in selected_neighbors_for_walk[-top_n:]]
                        if sample_low_degree_nodes
                        else selected_neighbors_for_walk[:top_n]
                    )
                    for n in selected_neighbors_for_walk:
                        walks.add(n)
                elif SELECTIVELY_CHOOSE_BY_SIMILARITY:
                    logging.info(
                        f"Selecting neighbors based on similarity for node {node}"
                    )
                    nodes_for_embeddings = set()

                    if HYBRID_SEMANTIC_AND_DEGREE:
                        nodes_for_embeddings = get_degree_of_nodes(
                            neighbors, store, offset=offset
                        )
                    else:
                        for n in neighbors:
                            if isinstance(n[0], (URIRef, BNode)) and n[0] != node:
                                nodes_for_embeddings.add(n[0])
                            if isinstance(n[2], (URIRef, BNode)) and n[2] != node:
                                nodes_for_embeddings.add(n[2])

                    selected_neighbors_for_walk = get_neighbors_based_on_semantics(
                        node,
                        [_ for _ in nodes_for_embeddings][:top_n]
                        + [_ for _ in nodes_for_embeddings][-top_n:],
                        tokenizer,
                        model,
                        store,
                        device_type,
                        similarity_threshold=similarity_threshold,
                    )
                    for n in selected_neighbors_for_walk:
                        walks.add(n)
                else:
                    # make every subject and object a node for starting the next walk
                    nodes_added = 0
                    for n in neighbors:
                        if isinstance(n[0], (URIRef, BNode)):
                            walks.add(n[0])
                            nodes_added += 1
                        if isinstance(n[2], (URIRef, BNode)):
                            walks.add(n[2])
                            nodes_added += 1
                    logging.info(
                        f"✓ Added {nodes_added} nodes to walk queue (current queue size: {len(walks)})"
                    )

    logging.info(
        f"Node {node} exploration has finished with sample size at: {len(representative_sample)}"
    )


if __name__ == "__main__":
    process_start_time = datetime.now()

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output_filename", help="Name of the output file", required=True
    )
    parser.add_argument(
        "--num_nodes",
        help="Number of nodes to sample (as an initial point for exploration)",
        type=int,
        default=10,
    )
    # default is 10, which is the number of nodes in the batch (for num of batches = 1 by default)
    parser.add_argument(
        "--batch_size",
        help="Size of the batch for each random process",
        type=int,
        default=10,
    )
    parser.add_argument(
        "--query_type",
        help="Type of query to run to sample initial nodes",
        choices=["random", "less_random"],
        type=str,
        default="random",
    )
    parser.add_argument(
        "--check_for_initial_similarity",
        action="store_true",
        help="Enable similarity check on initial random nodes",
    )
    parser.add_argument(
        "--sample_low_degree_nodes",
        action="store_true",
        help="Sample low degree nodes to capture some noise",
    )

    parser.add_argument("--ablation_mode", action="store_true", help="Ablation mode")
    parser.add_argument(
        "--file_suffix", help="Suffix for the file which stores random nodes", type=str
    )

    parser.add_argument(
        "--top_n",
        help="Return the top-n results of the SPARQL query",
        type=int,
        default=15,
    )
    parser.add_argument(
        "--offset",
        help="Number of nodes which can be batched in a single SPARQL query",
        type=int,
        default=10,
    )
    parser.add_argument(
        "--depth",
        help="Depth/number of hops to be done in the samplin (good initial value is 2)",
        type=int,
        required=True,
    )

    parser.add_argument(
        "--lower_delay",
        help="Lower delay for the delay between batches",
        type=float,
        default=2.0,
    )
    parser.add_argument(
        "--upper_delay",
        help="Upper delay for the delay between batches",
        type=float,
        default=3.0,
    )
    parser.add_argument(
        "--prune_percentage",
        help="Percentage of nodes to prune for each neighbor hop",
        type=lambda x: (
            float(x)
            if 0 <= float(x) <= 1
            else parser.error("prune_percentage must be between 0 and 1")
        ),
    )
    parser.add_argument(
        "--similarity_threshold",
        help="Threshold for the similarity check",
        type=float,
        default=0.8,
    )
    parser.add_argument(
        "--max_neighbors",
        help="Maximum number of neighbors to fetch per node (prevents hub node slowdown)",
        type=int,
        default=None,
    )
    parser.add_argument(
        "--use_turtle",
        action="store_true",
        help="Use Turtle format (slower, smaller file). Default is N-Triples (faster, larger file)",
    )

    parser.add_argument("--endpoint", help="Endpoint of the graph", required=True)
    args = parser.parse_args()

    if CHOOSE_BY_WEIGHTS:
        if not args.prune_percentage:
            raise ValueError(
                "prune_percentage is required when CHOOSE_BY_WEIGHTS is true"
            )

    if args.ablation_mode:
        if not args.file_suffix:
            raise ValueError("file_suffix is required when ablation_mode is true")
        if not os.path.exists(
            f"generate_sample/ablation_logs/nodes/random_nodes_sample_{args.file_suffix}.json"
        ):
            raise ValueError(f"The file {args.file_suffix} does not exist")

    g, store = get_graph_and_store(args.endpoint)
    logging.info("Graph and store loaded")

    depth = args.depth
    top_n = args.top_n
    offset = args.offset
    num_nodes = args.num_nodes
    query_type = args.query_type
    ablation_mode = args.ablation_mode
    max_neighbors = args.max_neighbors
    prune_percentage = args.prune_percentage
    similarity_threshold = args.similarity_threshold
    sample_low_degree_nodes = args.sample_low_degree_nodes
    check_for_initial_similarity = args.check_for_initial_similarity

    logging.info(
        f"For getting the initial random nodes, we will check for similarity: {check_for_initial_similarity}"
    )
    random_nodes = (
        get_random_nodes(
            g,
            num_nodes=num_nodes,
            use_better_query=True if query_type == "random" else False,
            check_for_similarity=check_for_initial_similarity,
        )
        if not ablation_mode
        else [
            rdflib.term.URIRef(_)
            for _ in json.load(
                open(
                    f"generate_sample/ablation_logs/nodes/random_nodes_sample_{args.file_suffix}.json",
                    "r",
                )
            )[args.endpoint][str(num_nodes)]
        ]
    )

    batch_size = args.batch_size
    # calculate the number of batches and process them in parallel
    num_batches = math.ceil(len(random_nodes) / batch_size)
    logging.info(
        f"Processing {len(random_nodes)} nodes in {num_batches} batches of {batch_size}"
    )

    with Manager() as manager:
        cache_results = manager.dict()
        representative_sample = manager.list()
        with Pool(batch_size) as p:
            for batch_num in range(num_batches):
                start_idx = batch_num * batch_size
                end_idx = min((batch_num + 1) * batch_size, len(random_nodes))
                batch_nodes = random_nodes[start_idx:end_idx]

                logging.info(
                    f"Processing batch {batch_num + 1}/{num_batches} with {len(batch_nodes)} nodes"
                )

                _ = p.starmap(
                    run_sample_for_node,
                    [
                        (
                            _node,
                            g,
                            store,
                            top_n,
                            offset,
                            cache_results,
                            representative_sample,
                            depth,
                            prune_percentage,
                            similarity_threshold,
                            sample_low_degree_nodes,
                            max_neighbors,
                        )
                        for _node in batch_nodes
                    ],
                )

                logging.info(
                    f"Local results have been collected for batch {batch_num + 1} with sample size at: {len(representative_sample)}"
                )
                time.sleep(random.uniform(args.lower_delay, args.upper_delay))

            final_samples = list(representative_sample)

        # for evaluation purposes
        cache_filename = "cache_results.json"
        if os.path.exists(cache_filename):
            os.remove(cache_filename)
        with open(cache_filename, "w", encoding="utf-8") as f:
            json.dump(dict(cache_results), f, indent=4, ensure_ascii=False)

    logging.info(f"All batches completed. Total samples: {len(final_samples)}")
    process_end_time = datetime.now()
    logging.info(
        f"Time taken to get random nodes: {process_end_time - process_start_time}"
    )

    start_time = datetime.now()
    logging.info(f"Total number of triples found: {len(final_samples)}")
    script_dir = os.path.dirname(os.path.abspath(__file__))
    use_ntriples = not args.use_turtle  # Default to N-Triples (faster)
    triples_to_turtle(
        final_samples, f"{script_dir}/{args.output_filename}", use_ntriples=use_ntriples
    )
    end_time = datetime.now()
    logging.info(
        f"Time taken to save the representative sample: {end_time - start_time}"
    )
