import os
import sys
import shutil
import math
import time
import random
import logging
import tldextract
import subprocess
from datetime import datetime
from multiprocessing import Pool, Manager
from fastapi.responses import JSONResponse
from fastapi import FastAPI, Depends, HTTPException, File, Form, UploadFile

from src.generate_void import run_generator
from src.helper_methods import check_sparql_endpoint
from src.data_models import GenerateVoidRequest, GenerateShexRequest

from src.shex_converter import extract_shex_from_void
from src.shex_printer import dict_to_shex_str

from config import ApplicationSettings

# Import sample generation functions
from generate_sample.methods import (
    get_graph_and_store,
    get_random_nodes,
    triples_to_turtle,
)
from generate_sample.get_sample import run_sample_for_node

settings = ApplicationSettings()


async def generate_void_task(
    kg_name: str,
    endpoint_url: str,
    select_topk_graphs: bool = False,
    topk: int = 10,
    pick_graphs_from_tail: bool = False,
    endpoint_type_checking: bool = False,
    specific_named_graphs: list[str] = None,
):

    if not endpoint_url:
        raise HTTPException(
            status_code=400,
            detail="No endpoint URL provided. In endpoint mode, a KG name and endpoint URL must be provided.",
        )

    if not check_sparql_endpoint(endpoint_url):
        raise HTTPException(status_code=400, detail="Invalid SPARQL endpoint URL.")

    extract_result = tldextract.extract(endpoint_url)
    domain_name = extract_result.domain

    void_filename = await run_generator(
        test_file_mode=False,
        repository=endpoint_url,
        select_topk_graphs=select_topk_graphs,
        topk=topk,
        pick_graphs_from_tail=pick_graphs_from_tail,
        endpoint_type_checking=endpoint_type_checking,
        specific_named_graphs=specific_named_graphs,
    )

    # datetime = str(datetime.now().strftime("%Y-%m-%dT%H-%M-%S"))
    kg_name_formatted = kg_name.replace(" ", "_").lower()
    redis_void_key = f"void_description_{kg_name_formatted}"
    with open(void_filename, "r") as file:
        void_content = file.read()

    res = settings.redis_conn.set(redis_void_key, void_content)
    if not res:
        return JSONResponse(
            content={
                "message": f"Failed to set the VOID description in Redis for the KG: {kg_name}. Potentially, the Redis connection is not working.",
                "kg_name": kg_name,
                "redis_void_key": redis_void_key,
            },
            status_code=500,
        )
    if os.path.exists(void_filename):
        os.remove(void_filename)

    return JSONResponse(
        content={
            "message": f"VOID description generated from uploaded endpoint: {kg_name}",
            "endpoint_url": endpoint_url,
            "kg_name": kg_name,
            "redis_void_key": redis_void_key,
        }
    )


async def generate_shex_task(kg_name: str, void_content: str):
    void_filepath = (
        f"/tmp/void_{kg_name}_{datetime.now().strftime("%Y-%m-%dT%H-%M-%S")}.ttl"
    )
    with open(void_filepath, "w+") as file:
        file.write(void_content)
    class_property_dict, additional_information, namespaces_list = (
        extract_shex_from_void(void_filepath)
    )
    shex_str = dict_to_shex_str(
        class_property_dict,
        namespaces_list,
        with_prefixes=True,
        save_shex_to_file=False,
    )

    kg_name_formatted = kg_name.replace(" ", "_").lower()
    redis_shex_key = f"shex_description_{kg_name_formatted}"

    res = settings.redis_conn.set(redis_shex_key, shex_str)
    if not res:
        return JSONResponse(
            content={
                "message": f"Failed to set the ShEx description in Redis for the KG: {kg_name}. Potentially, the Redis connection is not working.",
                "kg_name": kg_name,
                "redis_shex_key": redis_shex_key,
            },
            status_code=500,
        )

    if os.path.exists(void_filepath):
        os.remove(void_filepath)

    return JSONResponse(
        content={
            "message": f"ShEx description generated from uploaded endpoint: {kg_name}",
            "kg_name": kg_name,
            "redis_shex_key": redis_shex_key,
        }
    )


async def generate_kg_metadata_task(kg_name: str, endpoint_url: str):
    """Generate the metadata of a knowledge graph."""
    try:
        await generate_void_task(
            kg_name=kg_name,
            endpoint_url=endpoint_url,
            select_topk_graphs=False,
            topk=10,
            pick_graphs_from_tail=False,
            endpoint_type_checking=True,
            specific_named_graphs=None,
        )
        void_content = settings.redis_conn.get(
            f"void_description_{kg_name.replace(" ", "_").lower()}"
        )
        if not void_content:
            raise HTTPException(
                status_code=404,
                detail=f"VOID description not found for the KG: {kg_name}",
            )
        void_content_decoded = void_content.decode("utf-8")
        await generate_shex_task(kg_name=kg_name, void_content=void_content_decoded)
        return JSONResponse(
            content={
                "message": f"Metadata of the KG: {kg_name} generated successfully",
                "kg_name": kg_name,
            },
            status_code=200,
        )
    except Exception as e:
        logging.error(f"Error generating metadata for the KG: {kg_name}: {str(e)}")
        return JSONResponse(
            content={
                "message": f"Error generating metadata for the KG: {kg_name}: {str(e)}",
                "kg_name": kg_name,
            },
            status_code=500,
        )


async def generate_kg_sample_task(kg_name: str, endpoint_url: str):
    """Generate a sample of a knowledge graph."""
    if not endpoint_url:
        raise HTTPException(
            status_code=400,
            detail="No endpoint URL provided. A KG name and endpoint URL must be provided.",
        )

    if not check_sparql_endpoint(endpoint_url):
        raise HTTPException(status_code=400, detail="Invalid SPARQL endpoint URL.")

    # Default parameters
    depth = 2
    num_nodes = 10
    batch_size = 10
    query_type = "random"
    top_n = 15
    offset = 10
    prune_percentage = None
    similarity_threshold = 0.8
    sample_low_degree_nodes = False
    check_for_initial_similarity = False
    lower_delay = 2.0
    upper_delay = 3.0

    try:
        # Get graph and store
        g, store = get_graph_and_store(endpoint_url)
        logging.info("Graph and store loaded")

        # Get random nodes
        random_nodes = get_random_nodes(
            g,
            num_nodes=num_nodes,
            use_better_query=True if query_type == "random" else False,
            check_for_similarity=check_for_initial_similarity,
        )

        # Process nodes in batches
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
                            )
                            for _node in batch_nodes
                        ],
                    )

                    logging.info(
                        f"Local results have been collected for batch {batch_num + 1} with sample size at: {len(representative_sample)}"
                    )
                    time.sleep(random.uniform(lower_delay, upper_delay))

                final_samples = list(representative_sample)

        logging.info(f"All batches completed. Total samples: {len(final_samples)}")

        # Convert to turtle format (returns string when output_file is None)
        sample_content = triples_to_turtle(final_samples, output_file=None)

        # Store in Redis
        kg_name_formatted = kg_name.replace(" ", "_").lower()
        redis_sample_key = f"kg_sample_{kg_name_formatted}"
        res = settings.redis_conn.set(redis_sample_key, sample_content)

        if not res:
            return JSONResponse(
                content={
                    "message": f"Failed to set the KG sample in Redis for the KG: {kg_name}. Potentially, the Redis connection is not working.",
                    "kg_name": kg_name,
                    "redis_sample_key": redis_sample_key,
                },
                status_code=500,
            )

        return JSONResponse(
            content={
                "message": f"KG sample generated from uploaded endpoint: {kg_name}",
                "endpoint_url": endpoint_url,
                "kg_name": kg_name,
                "redis_sample_key": redis_sample_key,
            }
        )
    except Exception as e:
        logging.error(f"Error generating KG sample: {str(e)}", exc_info=True)
        return JSONResponse(
            content={
                "message": f"Error generating KG sample: {str(e)}",
                "kg_name": kg_name,
            },
            status_code=500,
        )
