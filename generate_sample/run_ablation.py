import os
import json
import time
import logging
import subprocess
import tldextract
from itertools import chain
from datetime import datetime

from evaluation_representative_sample import (
    get_ground_truth_predicates, get_predicates, get_graph_from_turtle_file, get_count_for_predicate, 
    get_triplet_count, scipy_mann_whitney_basic, get_random_nodes_sample
)


logging.getLogger().setLevel(logging.INFO)


def quick_append(data, file):
    """
    Quick append function to append the data to the file.

    :params: data: data to append
    :params: file: file to append the data to
    """
    existing = json.load(open(file)) if os.path.exists(file) else []
    existing.extend(data if isinstance(data, list) else [data])
    json.dump(existing, open(file, 'w'), indent=4)


def run_ablation_brute_force(endpoint: str, domain_name: str, endpoint_nodes: dict, predicate_ground_truth: list, total_triplet_count: int, batch_size: int, user_suffix: str):
    """
    Function runs the commands for the brute force ablation and returns the list of commands, domain name and total triplet count.

    :params: endpoint: endpoint to run the commands on
    :params: domain_name: domain name of the endpoint
    :params: endpoint_nodes: endpoint nodes
    :params: predicate_ground_truth: predicate ground truth
    :params: total_triplet_count: total triplet count of the endpoint
    """
    list_of_commands = []
    for choose_by_weights in [False, True]:
        for depth in [1, 2]:
            for num in endpoint_nodes[endpoint]:
                base_filename = f"samples/{domain_name}_{user_suffix}_{depth}_{num}_CBW={choose_by_weights}"

                full_command = None
                if choose_by_weights:
                    for prune_perc in [0.25, 0.50, 0.75]:
                        filename = f"{base_filename}_PP={prune_perc}"
                        full_command = f'''
                        export CHOOSE_BY_WEIGHTS={choose_by_weights} \
                            HYBRID_SEMANTIC_AND_DEGREE=False \
                            SELECTIVELY_CHOOSE_BY_DEGREE=False \
                            SELECTIVELY_CHOOSE_BY_SIMILARITY=False && \
                        python generate_sample/get_sample.py \
                            --num_nodes {num} \
                            --batch_size {batch_size} \
                            --ablation_mode \
                            --prune_percentage {prune_perc} \
                            --file_suffix "{domain_name}" \
                            --depth {depth} \
                            --output_filename "{filename}.ttl" \
                            --endpoint "{endpoint}"
                        '''.strip()
                        list_of_commands.append((full_command, f"{filename}.ttl"))
                else:
                    full_command = f'''
                    export CHOOSE_BY_WEIGHTS={choose_by_weights} \
                        HYBRID_SEMANTIC_AND_DEGREE=False \
                        SELECTIVELY_CHOOSE_BY_DEGREE=False \
                        SELECTIVELY_CHOOSE_BY_SIMILARITY=False && \
                    python generate_sample/get_sample.py \
                        --num_nodes {num} \
                        --batch_size {batch_size} \
                        --ablation_mode \
                        --file_suffix "{domain_name}" \
                        --depth {depth} \
                        --output_filename "{base_filename}.ttl" \
                        --endpoint "{endpoint}"
                    '''.strip()
                    list_of_commands.append((full_command, f"{base_filename}.ttl"))

    logging.info(f"Running {len(list_of_commands)} commands")
    return list_of_commands, domain_name, total_triplet_count


def run_ablation_degree_based(endpoint: str, domain_name: str, endpoint_nodes: dict, predicate_ground_truth: list, total_triplet_count: int, batch_size: int, user_suffix: str):
    """
    Function runs the commands for degree based ablation and returns the list of commands, domain name and total triplet count.

    :params: endpoint: endpoint to run the commands on
    :params: domain_name: domain name of the endpoint
    :params: endpoint_nodes: endpoint nodes
    :params: predicate_ground_truth: predicate ground truth
    :params: total_triplet_count: total triplet count of the endpoint
    """
    list_of_commands = []
    for depth in [2, 3]:
        for num in ["20", "40", "80"]:
            for top_n in [10, 20, 40]:
                base_filename = f"generate_sample/samples/{domain_name}_{user_suffix}_{depth}_{num}_TOPN={top_n}"

                for prune_perc in [0.25, 0.50, 0.75]:
                    filename = f"{base_filename}_PP={prune_perc}"
                    full_command = f'''
                    export CHOOSE_BY_WEIGHTS=True \
                        HYBRID_SEMANTIC_AND_DEGREE=False \
                        SELECTIVELY_CHOOSE_BY_DEGREE=True \
                        SELECTIVELY_CHOOSE_BY_SIMILARITY=False && \
                    python generate_sample/get_sample.py \
                        --num_nodes {num} \
                        --batch_size {batch_size} \
                        --ablation_mode \
                        --prune_percentage {prune_perc} \
                        --file_suffix "{domain_name}" \
                        --depth {depth} \
                        --top_n {top_n} \
                        --output_filename "{filename}.ttl" \
                        --endpoint "{endpoint}"
                    '''.strip()
                    list_of_commands.append((full_command, f"{filename}.ttl"))

    logging.info(f"Running {len(list_of_commands)} commands")
    return list_of_commands, domain_name, total_triplet_count


def run_ablation_semantic_based(endpoint: str, domain_name: str, endpoint_nodes: dict, predicate_ground_truth: list, total_triplet_count: int, batch_size: int, user_suffix: str):
    """
    Function runs the commands for the semantic similarity based ablation and returns the list of commands, domain name and total triplet count.

    :params: endpoint: endpoint to run the commands on
    :params: domain_name: domain name of the endpoint
    :params: endpoint_nodes: endpoint nodes
    :params: predicate_ground_truth: predicate ground truth
    :params: total_triplet_count: total triplet count of the endpoint
    """
    list_of_commands = []
    for hybrid_sem_degree_flag in [False, True]:
        for depth in [2, 3]:
            for num in ["10", "20", "40"]:
                base_filename = f"generate_sample/samples/{domain_name}_{user_suffix}_{depth}_{num}_HSD={hybrid_sem_degree_flag}"

                for top_n in [10, 20, 40]:
                    for prune_perc in [0.25, 0.50, 0.75]:
                        for sim_threshold in [0.6, 0.8]:
                            filename = f"{base_filename}_PP={prune_perc}_TOPN={top_n}_ST={sim_threshold}"
                            if os.path.exists(f"{filename}.ttl"):
                                print(f"Skipping (already exists): {filename}")
                                continue
                            full_command = f'''
                            export CHOOSE_BY_WEIGHTS=True \
                                HYBRID_SEMANTIC_AND_DEGREE={hybrid_sem_degree_flag} \
                                SELECTIVELY_CHOOSE_BY_DEGREE=False \
                                SELECTIVELY_CHOOSE_BY_SIMILARITY=True && \
                            python generate_sample/get_sample.py \
                                --num_nodes {num} \
                                --batch_size {batch_size} \
                                --ablation_mode \
                                --prune_percentage {prune_perc} \
                                --file_suffix "{domain_name}" \
                                --similarity_threshold {sim_threshold} \
                                --top_n {top_n} \
                                --depth {depth} \
                                --output_filename "{filename}.ttl" \
                                --endpoint "{endpoint}"
                            '''.strip()
                            list_of_commands.append((full_command, f"{filename}.ttl"))

    logging.info(f"Running {len(list_of_commands)} commands")
    return list_of_commands, domain_name, total_triplet_count


def get_endpoint_info(endpoint: str, use_better_query: bool):
    """
    Function gets the endpoint info and returns the endpoint nodes, predicate ground truth, total triplet count and domain name.

    :params: endpoint: endpoint to get the info from
    :params: use_better_query: whether to use the better query or not for random node selection
    """
    endpoint_nodes = dict()
    extracted = tldextract.extract(endpoint)
    random_sample_filename = f"generate_sample/ablation_logs/nodes/random_nodes_sample_{extracted.domain}.json"

    if not os.path.exists(random_sample_filename):
        random_nodes_sample = get_random_nodes_sample([10, 20, 40, 80], endpoint, use_better_query)
        endpoint_nodes[endpoint] = random_nodes_sample

        with open(random_sample_filename, "w", encoding="utf-8") as f:
            json.dump(dict(endpoint_nodes), f, indent=4, ensure_ascii=False)

    logging.info(f"Loading random nodes sample for {extracted.domain}")
    endpoint_nodes = json.load(open(f"generate_sample/ablation_logs/nodes/random_nodes_sample_{extracted.domain}.json", "r"))
    predicate_ground_truth = get_ground_truth_predicates(endpoint)
    total_triplet_count = get_triplet_count(endpoint)
    logging.info(f"Total triplet count for endpoint: {endpoint} is: {total_triplet_count}")

    return endpoint_nodes, predicate_ground_truth, total_triplet_count, extracted.domain


def run_commands(list_of_commands: list, endpoint: str, domain_name: str, user_suffix: str, total_triplet_count: int) -> None:
    """
    Function runs the commands for the ablation study and saves the results in the given filepath.

    :params: list_of_commands: list of commands to run
    :params: endpoint: endpoint to run the commands on
    :params: domain_name: domain name of the endpoint
    :params: user_suffix: suffix to the user
    :params: total_triplet_count: total triplet count of the endpoint
    """
    for full_command, filepath in list_of_commands:
        start_time = datetime.now()
        exit_code = subprocess.call(full_command, shell=True)
        end_time = datetime.now()
        if exit_code != 0:
            raise Exception(f"Error running command: {full_command}")

        time.sleep(10) # after running the command, wait for 10 seconds to avoid rate limiting
        g = get_graph_from_turtle_file(filepath)
        predicate_extracted = get_predicates(g, debug=False)
        not_extracted_predicates = set(predicate_ground_truth) - set(predicate_extracted)
        r = [get_count_for_predicate(endpoint, p_) for p_ in not_extracted_predicates]
        result = dict(chain.from_iterable(d.items() for d in r))

        statistic, p_value = scipy_mann_whitney_basic(filepath, endpoint)

        ablation_result = [{
            "filename": filepath,
            "statistic": statistic,
            "p_value": p_value,
            "time_taken": str(end_time - start_time),
            "triplets_extracted": len(g),
            "num_predicates_not_extracted": len(not_extracted_predicates),
            "predicates_not_extracted": result,
            "total_triplet_count": total_triplet_count
        }]
        quick_append(ablation_result, f"generate_sample/ablation_logs/results/{domain_name}_{user_suffix}.json")
        logging.info(f"Ablation result for {filepath} saved with time_taken: {end_time - start_time}")


def get_report(filepath: str) -> None:
    """
    Function gets the report for the ablation study and prints the results.

    :params: filepath: filepath to the results
    """
    result = json.load(open(filepath, "r"))
    for r in result:
        metadata = r["filename"].replace(".ttl", "").split("/")[2].split("_")
        depth = metadata[2]
        num_nodes = metadata[3]
        other_params = ", ".join(metadata[4:])
        triplets_extracted = r["triplets_extracted"]
        num_predicates_not_extracted =r["num_predicates_not_extracted"]
        max_predicate_not_extracted = max(r["predicates_not_extracted"], key=r["predicates_not_extracted"].get)
        total_triplets_of_max_predicate = r["predicates_not_extracted"][max_predicate_not_extracted]
        triplets_not_extracted = r["predicates_not_extracted"]
        total_triplet_count = r["total_triplet_count"]

        print(f"""
        Depth: {depth}, Nodes: {num_nodes}, 
        Other Params: {other_params}, 
        Triplets extracted: {triplets_extracted}, 
        Not Extracted: {num_predicates_not_extracted}, 
        Best missed predicate: {max_predicate_not_extracted},
        Total triplets of best missed predicate: {total_triplets_of_max_predicate},
        Total: {total_triplet_count}
        """)


if __name__ == "__main__":
    # Run the ablation for the OpenCitations Meta endpoint (brute force)
    endpoint = "https://data.gesis.org/gesiskg/sparql"
    endpoint_nodes, predicate_ground_truth, total_triplet_count, domain_name = get_endpoint_info(endpoint, False)
    # list_of_commands, domain_name, triplet_count = run_ablation_semantic_based(
    #     endpoint, domain_name, endpoint_nodes, predicate_ground_truth, total_triplet_count, 2, "gesis")
    # logging.info(f"Running {len(list_of_commands)} scenarios")
    # run_commands(list_of_commands, endpoint, domain_name, "meta", triplet_count)
