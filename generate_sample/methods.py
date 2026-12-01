import os
import time
import rdflib
import random
import logging
import requests
from tqdm import tqdm
from datetime import datetime
from rdflib import Graph, URIRef
from SPARQLWrapper import SPARQLWrapper, JSON
from rdflib.plugins.stores import sparqlstore
from concurrent.futures import ThreadPoolExecutor
from rdflib.namespace import RDF, RDFS, FOAF, XSD

import torch
import torch.nn.functional as F
from transformers import AutoTokenizer, AutoModel

try:
    from .sparql_queries import (
        TRIPLET_COUNT_QUERY,
        RANDOMIZED_NODE_SELECTION_QUERY,
        LESS_RANDOMIZED_NODE_SELECTION_QUERY,
    )
except ImportError:
    # Fallback for when running as a script from the directory
    from sparql_queries import (
        TRIPLET_COUNT_QUERY,
        RANDOMIZED_NODE_SELECTION_QUERY,
        LESS_RANDOMIZED_NODE_SELECTION_QUERY,
    )

from dotenv import load_dotenv

load_dotenv()


logging.getLogger().setLevel(logging.INFO)


def get_graph_and_store(endpoint: str):
    """
    Get the graph and store from the endpoint.
    """
    store = sparqlstore.SPARQLStore(query_endpoint=endpoint)
    g = Graph(store=store)

    return g, store


def get_number_of_triples(
    g: Graph, store: sparqlstore.SPARQLStore, threshold: float = 0.15
):
    start_time = datetime.now()
    results = g.query(TRIPLET_COUNT_QUERY)
    total_triples = int([str(row[0]) for row in results][0])
    logging.info(f"Total triples: {total_triples} with threshold: {threshold}")
    threshold = int(total_triples * threshold)
    end_time = datetime.now()
    logging.info(f"Time taken to get total triples: {end_time - start_time}")

    return total_triples, threshold


def get_random_nodes(
    g: Graph,
    num_nodes: int = 10,
    use_better_query: bool = True,
    check_for_similarity: bool = False,
    model_max_length: int = 512,
):
    """
    Get random nodes from the graph.

    Args:
      g: The graph to get the random nodes from
      num_nodes: The number of random nodes to get

    Returns:
      A list of random nodes
    """
    start_time = datetime.now()
    selected_query = (
        RANDOMIZED_NODE_SELECTION_QUERY
        if use_better_query
        else LESS_RANDOMIZED_NODE_SELECTION_QUERY
    )

    # sample twice the random nodes if we are checking for similarity (and select them)
    num_nodes = num_nodes * 2 if check_for_similarity else num_nodes
    results = g.query(selected_query.format(num_nodes=num_nodes))
    random_nodes = [row[0] for row in results]

    if check_for_similarity:
        tokenizer, model, device_type = get_model()

        random_nodes_desc = [
            "\n".join(f"{pred}, {obj}" for pred, obj in g.predicate_objects(node))
            for node in random_nodes
        ]
        encoded_input = tokenizer(
            random_nodes_desc,
            padding="max_length",
            max_length=model_max_length,
            truncation=True,
            return_tensors="pt",
        )
        logging.info(f"Encoded input shape: {encoded_input['input_ids'].shape}")

        with torch.no_grad():
            outputs = model(**encoded_input)
            logging.info(f"Outputs shape: {outputs.last_hidden_state.shape}")
            embeddings = F.normalize(outputs.last_hidden_state[:, -1].cpu(), p=2, dim=1)
            similarity_matrix = torch.mm(embeddings, embeddings.transpose(0, 1))

            distance_matrix = 1 - similarity_matrix
            num_sentences = len(random_nodes_desc)
            least_similar_pairs = []
            for i in range(num_sentences):
                for j in range(i + 1, num_sentences):
                    least_similar_pairs.append(((i, j), distance_matrix[i, j]))

            logging.info("Computed distance matrix")

            least_similar_pairs.sort(key=lambda item: item[1], reverse=True)

            selected_random_nodes = set()
            for (i, j), distance in least_similar_pairs:
                if len(selected_random_nodes) >= num_nodes:
                    break

                if i not in selected_random_nodes:
                    selected_random_nodes.add(i)

                if len(selected_random_nodes) >= num_nodes:
                    break

                if j not in selected_random_nodes:
                    selected_random_nodes.add(j)

            random_nodes = [random_nodes[_] for _ in selected_random_nodes]

    end_time = datetime.now()
    logging.info(f"Time taken to get random nodes: {end_time - start_time}")
    return random_nodes


def get_neighbors(
    node: URIRef, store: sparqlstore.SPARQLStore, max_neighbors: int = None
):
    """
    Get the neighbors of a node by serializing and looking at both the incoming and outgoing edges.

    Args:
      node: The node to get the neighbors of
      max_neighbors: Maximum number of neighbors to return (None = unlimited)

    Returns:
      A list of neighbors
    """

    if not isinstance(node, URIRef):
        logging.error(f"Expected URIRef, got {type(node)}: {node}")
        return []

    if not is_valid_uri(node):
        logging.error(f"Invalid URI (contains spaces or invalid characters): {node}")
        return []

    max_retries = 3
    retry_delay = 2
    success = False

    limit_clause = f"LIMIT {max_neighbors}" if max_neighbors else ""
    GET_NEIGHBORS_QUERY = f"""
    SELECT DISTINCT ?subject ?predicate ?object
    WHERE {{
        {{
            {node.n3()} ?predicate ?object .
            BIND({node.n3()} AS ?subject)
        }}
        UNION
        {{
            ?subject ?predicate {node.n3()} .
            BIND({node.n3()} AS ?object)
        }}
    }}
    {limit_clause}
    """
    g = Graph(store=store)
    time.sleep(random.uniform(0.5, 1.0))

    for attempt in range(max_retries):
        try:
            query_start = time.time()
            limit_msg = f" (max {max_neighbors})" if max_neighbors else ""
            logging.info(f"🔍 Querying neighbors for {node}{limit_msg}...")
            results = g.query(GET_NEIGHBORS_QUERY)

            # Convert to list to get count for progress bar
            results_list = list(results)
            query_time = time.time() - query_start
            logging.info(
                f"✓ Query completed in {query_time:.2f}s, received {len(results_list)} results"
            )

            # Filter out triples with invalid URIs
            filtered_results = []
            invalid_count = 0

            # Add progress bar if there are many results
            iterator = tqdm(
                results_list,
                desc=f"Processing {len(results_list)} neighbors",
                unit="triple",
                disable=len(results_list) < 100,  # Only show for 100+ results
            )

            for row in iterator:
                is_valid = True
                # Check if subject and object are valid URIs (if they are URIRefs)
                if isinstance(row[0], URIRef) and not is_valid_uri(row[0]):
                    is_valid = False
                    invalid_count += 1
                if isinstance(row[2], URIRef) and not is_valid_uri(row[2]):
                    is_valid = False
                    invalid_count += 1

                if is_valid:
                    filtered_results.append((row[0], row[1], row[2]))

            if invalid_count > 0:
                logging.warning(
                    f"Filtered out {invalid_count} triples with invalid URIs for node {node}"
                )

            return filtered_results
        except Exception as e:
            if attempt < max_retries - 1:
                logging.warning(
                    f"Attempt {attempt + 1} failed: {e}. Retrying in {retry_delay} seconds..."
                )
                time.sleep(retry_delay)
                retry_delay *= 2
            else:
                logging.error(
                    f"All {max_retries} attempts failed to get neighbors for {node}: {e}"
                )
                return []


def triples_to_turtle(triples_list: list, output_file: str, use_ntriples: bool = True):
    """
    Convert a list of RDF triples to N-Triples or Turtle format.

    Args:
        triples_list: List of tuples (subject, predicate, object)
        output_file: File path to save the output
        use_ntriples: If True, use N-Triples format (MUCH faster, default=True)

    Returns:
        None
    """
    format_name = "N-Triples" if use_ntriples else "Turtle"

    logging.info(
        f"Starting to convert {len(triples_list)} triples to {format_name} format..."
    )

    if use_ntriples:
        # TRUE STREAMING: Write N-Triples directly without RDFlib graph
        logging.info("⚡ Using N-Triples format - streaming directly to disk!")
        with open(output_file, "w", encoding="utf-8") as f:
            for triple in tqdm(triples_list, desc="Writing N-Triples", unit="triple"):
                subject, predicate, obj = triple
                # N-Triples format: <s> <p> <o> .
                f.write(f"{subject.n3()} {predicate.n3()} {obj.n3()} .\n")

        logging.info(f"✓ N-Triples saved to {output_file}")
        print(f"N-Triples output saved to {output_file}")
    else:
        # Turtle format (slower, builds in memory)
        logging.info("Using Turtle format (this will take much longer)...")
        g = Graph()
        g.bind("rdf", RDF)
        g.bind("rdfs", RDFS)
        g.bind("foaf", FOAF)
        g.bind("xsd", XSD)

        logging.info("Adding triples to graph...")
        for triple in tqdm(triples_list, desc="Adding triples to graph", unit="triple"):
            subject, predicate, obj = triple
            g.add((subject, predicate, obj))

        logging.info(f"Serializing to Turtle format (building in memory)...")
        with open(output_file, "wb") as f:
            g.serialize(destination=f, format="turtle")

        logging.info(f"✓ Turtle saved to {output_file}")
        print(f"Turtle output saved to {output_file}")


def get_model(model_name: str = "Qwen/Qwen3-Embedding-0.6B"):
    output_attentions = False
    tokenizer = AutoTokenizer.from_pretrained(
        model_name, padding_side="left", trust_remote_code=True
    )
    model = AutoModel.from_pretrained(
        model_name,
        trust_remote_code=True,
        output_attentions=output_attentions,
        torch_dtype=torch.bfloat16,
        attn_implementation=(
            "flash_attention_2" if torch.cuda.is_available() else "sdpa"
        ),
    )
    device_type = "cuda" if torch.cuda.is_available() else "cpu"
    model = model.to(device_type)

    return tokenizer, model, device_type


def mean_pooling(model_output: torch.Tensor, attention_mask: torch.Tensor):
    token_embeddings = model_output
    input_mask_expanded = (
        attention_mask.unsqueeze(-1).expand(token_embeddings.size()).float()
    )
    return torch.sum(token_embeddings * input_mask_expanded, 1) / torch.clamp(
        input_mask_expanded.sum(1), min=1e-9
    )


def get_neighbor_description(tuple_: tuple[URIRef, sparqlstore.SPARQLStore, bool]):
    max_retries = 3
    retry_delay = 2
    success = False

    node, store, add_delay = tuple_

    # Validate URI before processing
    if isinstance(node, URIRef) and not is_valid_uri(node):
        logging.warning(f"Skipping invalid URI in get_neighbor_description: {node}")
        return ""

    for attempt in range(max_retries):
        try:
            if add_delay:
                lower_bound = 1.0
                upper_bound = 2.0
                time.sleep(random.uniform(lower_bound, upper_bound))
            g = Graph(store=store)
            return "\n".join(
                f"{pred}, {obj}" for pred, obj in g.predicate_objects(node)
            )
        except Exception as e:
            if attempt < max_retries - 1:
                logging.warning(
                    f"Attempt {attempt + 1} failed: {e}. Retrying in {retry_delay} seconds..."
                )
                time.sleep(retry_delay)
                retry_delay *= 2
            else:
                logging.error(f"Error getting neighbor description for {node}: {e}")
                return ""


def get_neighbors_based_on_semantics(
    node: URIRef,
    neighbors: list,
    tokenizer: AutoTokenizer,
    model: AutoModel,
    store: sparqlstore.SPARQLStore,
    device_type: str,
    model_max_length: int = 2048,
    workers_num_for_query: int = 10,
    batch_size: int = 256,
    similarity_threshold: float = 0.80,
    mode: str = "runpod",
):
    """Get the neighbors of a node based on the semantics of the neighbors."""
    # Filter out invalid URIs from neighbors
    valid_neighbors = [
        n for n in neighbors if isinstance(n, URIRef) and is_valid_uri(n)
    ]
    invalid_count = len(neighbors) - len(valid_neighbors)
    if invalid_count > 0:
        logging.warning(f"Filtered out {invalid_count} invalid neighbor URIs")

    nodes_for_embeddings = [node] + valid_neighbors
    with ThreadPoolExecutor(max_workers=workers_num_for_query) as executor:
        neighborhood_descriptions = list(
            tqdm(
                executor.map(
                    get_neighbor_description,
                    [(node, store, False) for node in nodes_for_embeddings],
                ),
                total=len(nodes_for_embeddings),
            )
        )

    # initialize list to store batch results (and concatenate them later)
    # attention_masks = [] # needed if the model output needs to be mean pooled
    all_outputs = []
    total_samples = len(neighborhood_descriptions)
    print(f"Total samples: {total_samples}")

    if mode != "runpod":
        # update the first description to be the query
        query = "Given this node, find the neighbors that are most similar to it: "
        neighborhood_descriptions[0] = query + neighborhood_descriptions[0]
        # calculate max length (512, tokenizer.model_max_length) since we are doing mean pooling later so that the attention mask is the same size
        encoded_input = tokenizer(
            neighborhood_descriptions,
            padding="max_length",
            max_length=model_max_length,
            truncation=True,
            return_tensors="pt",
        )

        logging.info(f"Starting to embed neighbors at device: {device_type}")
        with torch.no_grad():
            for i in tqdm(range(0, total_samples, batch_size)):
                end_idx = min(i + batch_size, total_samples)

                batch_input_ids = encoded_input["input_ids"][i:end_idx].to(device_type)
                batch_attention_mask = encoded_input["attention_mask"][i:end_idx].to(
                    device_type
                )
                batch_output = model(
                    input_ids=batch_input_ids, attention_mask=batch_attention_mask
                )
                all_outputs.append(batch_output.last_hidden_state[:, -1].cpu())
                # attention_masks.append(batch_attention_mask.cpu())

                del batch_output, batch_input_ids, batch_attention_mask
                torch.cuda.empty_cache()

        del encoded_input
    else:
        runpod_api_key = os.getenv("RUNPOD_API_KEY")
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {runpod_api_key}",
        }

        for i in tqdm(range(0, total_samples, 2048)):
            end_idx = min(i + 2048, total_samples)
            selected_neighborhood_descriptions = neighborhood_descriptions[i:end_idx]
            data = {"input": {"input": selected_neighborhood_descriptions}}

            runpod_id = os.getenv("RUNPOD_ID")
            response = requests.post(
                f"https://api.runpod.ai/v2/{runpod_id}/runsync",
                headers=headers,
                json=data,
            )
            embeddings = [
                torch.Tensor(_["embedding"]) for _ in response.json()["output"]["data"]
            ]
            all_outputs.extend(embeddings)

    merged_output = (
        torch.cat(all_outputs, dim=0)
        if mode != "runpod"
        else torch.stack(all_outputs, dim=0)
    )

    logging.info(f"merged output shape: {merged_output.shape}")
    # merged_attention_masks = torch.cat(attention_masks, dim=0)
    # sentence_embeddings = mean_pooling(merged_output, merged_attention_masks)

    similarity_scores = F.cosine_similarity(
        merged_output[0:1], merged_output[1:], dim=1
    ).tolist()
    logging.info(f"similarity scores: {similarity_scores}")
    scores_with_index = zip(range(len(similarity_scores)), similarity_scores)
    sorted_scores_with_index = sorted(
        scores_with_index, key=lambda x: x[1], reverse=False
    )
    selected_neighbors = [
        nodes_for_embeddings[_[0]]
        for _ in sorted_scores_with_index
        if _[1] < similarity_threshold and _[0] != 0
    ]

    logging.info(f"Selected neighbors: {len(selected_neighbors)}")
    return selected_neighbors if len(selected_neighbors) > 0 else neighbors


def is_valid_uri(uri_ref: URIRef) -> bool:
    """
    Check if a URIRef is a valid URI (no spaces, proper format).

    Args:
        uri_ref: The URIRef to validate

    Returns:
        True if valid, False otherwise
    """
    uri_str = str(uri_ref)
    # Check for spaces and other invalid characters
    if " " in uri_str or "\n" in uri_str or "\r" in uri_str or "\t" in uri_str:
        return False
    # Check if it's not empty
    if not uri_str or uri_str.strip() == "":
        return False
    return True


def get_degree_of_nodes(
    neighbors: list,
    store: sparqlstore.SPARQLStore,
    offset: int = 50,
):
    """Get the degree of nodes in the neighbors list."""
    nodes = []
    degree_results = []
    invalid_uris = []

    for row in neighbors:
        # do not consider if the node is a literal or blank node
        if isinstance(row[0], URIRef):
            if is_valid_uri(row[0]):
                nodes.append(f"<{row[0]}>")
            else:
                invalid_uris.append(str(row[0]))
        if isinstance(row[2], URIRef):
            if is_valid_uri(row[2]):
                nodes.append(f"<{row[2]}>")
            else:
                invalid_uris.append(str(row[2]))

    if invalid_uris:
        logging.warning(
            f"Filtered out {len(invalid_uris)} invalid URIs with spaces or invalid characters"
        )
        logging.debug(f"Sample invalid URIs: {invalid_uris[:5]}")

    nodes_set = list(set(nodes))
    g = Graph(store=store)

    for i in tqdm(range(0, len(nodes_set), offset), desc="Getting degree of nodes"):
        nodes_str = " ".join(nodes_set[i : i + offset])
        degree_query = f"""
        SELECT ?node (COUNT(*) as ?degree) 
        WHERE {{
            VALUES ?node {{ {nodes_str} }}
            {{
                ?node ?p ?connection .
            }} UNION {{
                ?connection ?p ?node .
            }}
        }}
        GROUP BY ?node
        """
        max_retries = 3
        retry_delay = 2
        success = False

        for attempt in range(max_retries):
            try:
                chunked_results = g.query(degree_query)
                degree_results.extend(list(chunked_results))
                success = True
                break
            except Exception as e:
                if attempt < max_retries - 1:
                    logging.warning(
                        f"Attempt {attempt + 1} failed: {e}. Retrying in {retry_delay} seconds..."
                    )
                    time.sleep(retry_delay)
                    retry_delay *= 2
                else:
                    logging.error(
                        f"All {max_retries} attempts failed to get degree of nodes: {e}, skipping it with degree_results: {len(degree_results)}"
                    )

        if not success:
            logging.info(f"Skipped chunk for {i} after {max_retries} failed attempts")
    # take the neighbors with the highest degree and then return the neighbors
    sorted_results = sorted(degree_results, key=lambda x: int(x[1]), reverse=True)
    return [t[0] for t in sorted_results]


def get_predicate_report(endpoint: str, ttl_file: str):
    g = Graph()
    g.parse(ttl_file, format="turtle")

    ttl_query = """
    SELECT DISTINCT ?p
    WHERE { ?s ?p ?o . }
    """
    ttl_predicates = set(str(row.p) for row in g.query(ttl_query))

    sparql = SPARQLWrapper(endpoint)
    sparql.setQuery("""
    SELECT ?p (COUNT(*) AS ?count)
    WHERE { ?s ?p ?o . }
    GROUP BY ?p
    ORDER BY DESC(?count)
    """)
    sparql.setReturnFormat(JSON)
    results = sparql.query().convert()

    in_ttl = {}
    not_in_ttl = {}

    for row in results["results"]["bindings"]:
        pred = row["p"]["value"]
        count = int(row["count"]["value"])
        if pred in ttl_predicates:
            in_ttl[pred] = count
        else:
            not_in_ttl[pred] = count

    total_endpoint = sum(in_ttl.values()) + sum(not_in_ttl.values())
    total_in_ttl = sum(in_ttl.values())
    total_not_in_ttl = sum(not_in_ttl.values())

    print("=" * 60)
    print(f"{'PREDICATES IN TTL SAMPLE':^60}")
    print("=" * 60)
    for pred, count in sorted(in_ttl.items(), key=lambda x: -x[1]):
        coverage = (count / total_endpoint) * 100
        print(f"  {pred}")
        print(f"    triples: {count:,}  ({coverage:.2f}% of total)")

    print()
    print("=" * 60)
    print(f"{'PREDICATES NOT IN TTL SAMPLE':^60}")
    print("=" * 60)
    for pred, count in sorted(not_in_ttl.items(), key=lambda x: -x[1]):
        coverage = (count / total_endpoint) * 100
        print(f"  {pred}")
        print(f"    triples: {count:,}  ({coverage:.2f}% of total)")

    print()
    print("=" * 60)
    print(f"{'SUMMARY':^60}")
    print("=" * 60)
    print(f"  Total triples in endpoint:       {total_endpoint:,}")
    print(f"  Triples covered by TTL sample:   {total_in_ttl:,}  ({(total_in_ttl/total_endpoint)*100:.2f}%)")
    print(f"  Triples NOT in TTL sample:       {total_not_in_ttl:,}  ({(total_not_in_ttl/total_endpoint)*100:.2f}%)")
    print(f"  Predicates in TTL:               {len(in_ttl)}")