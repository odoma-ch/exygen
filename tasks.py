import os
import sys
import shutil
import logging
import tldextract
import subprocess
from datetime import datetime
from fastapi.responses import JSONResponse
from fastapi import FastAPI, Depends, HTTPException, File, Form, UploadFile

from src.generate_void import run_generator
from src.helper_methods import check_sparql_endpoint
from src.data_models import GenerateVoidRequest, GenerateShexRequest

from src.shex_converter import extract_shex_from_void
from src.shex_printer import dict_to_shex_str

from config import ApplicationSettings

settings = ApplicationSettings()


async def generate_void_task(
    kg_name: str, endpoint_url: str, select_topk_graphs: bool = False,
    topk: int = 10, pick_graphs_from_tail: bool = False, endpoint_type_checking: bool = False):
    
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
    void_filepath = f"/tmp/void_{kg_name}_{datetime.now().strftime("%Y-%m-%dT%H-%M-%S")}.ttl"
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


async def generate_kg_sample_task(kg_name: str, endpoint_url: str):
    """Generate a sample of a knowledge graph."""
    if not endpoint_url:
        raise HTTPException(
            status_code=400,
            detail="No endpoint URL provided. A KG name and endpoint URL must be provided.",
        )

    if not check_sparql_endpoint(endpoint_url):
        raise HTTPException(status_code=400, detail="Invalid SPARQL endpoint URL.")

    kg_name_formatted = kg_name.replace(" ", "_").lower()
    datetime_str = datetime.now().strftime("%Y-%m-%dT%H-%M-%S")
    output_filename = f"samples/{kg_name_formatted}_sample_{datetime_str}.ttl"
    
    script_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "generate_sample", "get_sample.py")
    
    # Use default parameters: depth=2, num_nodes=10, batch_size=10, query_type=random
    cmd = [
        sys.executable, script_path,
        "--endpoint", endpoint_url,
        "--output_filename", output_filename,
        "--depth", "2",
        "--num_nodes", "10",
        "--batch_size", "10",
        "--query_type", "random",
    ]
    
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        output_filepath = os.path.join(os.path.dirname(os.path.dirname(__file__)), "generate_sample", output_filename)
        
        if os.path.exists(output_filepath):
            with open(output_filepath, "r") as file:
                sample_content = file.read()
            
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
            
            os.remove(output_filepath)
            
            return JSONResponse(
                content={
                    "message": f"KG sample generated from uploaded endpoint: {kg_name}",
                    "endpoint_url": endpoint_url,
                    "kg_name": kg_name,
                    "redis_sample_key": redis_sample_key,
                }
            )
        else:
            return JSONResponse(
                content={
                    "message": f"Sample generation completed but output file not found: {output_filepath}",
                    "kg_name": kg_name,
                },
                status_code=500,
            )
    except subprocess.CalledProcessError as e:
        return JSONResponse(
            content={
                "message": f"Error generating KG sample: {e.stderr}",
                "kg_name": kg_name,
            },
            status_code=500,
        )
