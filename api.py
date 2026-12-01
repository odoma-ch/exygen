import uuid
import random
from typing import List, Optional
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi import FastAPI, HTTPException, Depends

import time
import logging
import requests
from rq import Queue
from rq.job import Job
from redis import Redis
from typing import Annotated
from functools import lru_cache
from rq.exceptions import NoSuchJobError

from rdflib.plugins.stores import sparqlstore

from config import ApplicationSettings
from src.helper_methods import check_sparql_endpoint
from generate_sample.sparql_queries import TRIPLET_COUNT_QUERY
from data_models import (
    GenerateVoidRequest,
    GenerateResponse,
    GenerateShexRequest,
    JobStatusRequest,
    Request,
)
from tasks import (
    generate_void_task,
    generate_shex_task,
    generate_kg_sample_task,
    generate_kg_metadata_task,
)


app = FastAPI(
    title="Exygen API",
    description="Exygen API for generating VOID and ShEx files from SPARQL endpoints",
    version="1.0.0",
    license_info={
        "name": "Proprietary - Copyright (c) 2026 Odoma Sàrl",
        "url": "https://github.com/odoma-ch/exygen/blob/main/LICENSE",
    }
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@lru_cache
def get_settings():
    return ApplicationSettings()


@app.post("/generate_void", response_model=GenerateResponse)
async def generate_void(
    request: GenerateVoidRequest,
    settings: Annotated[ApplicationSettings, Depends(get_settings)],
):
    """
    Generate a VOID file from a SPARQL endpoint and queue the job in the Redis queue.
    Returns the job ID.

    Example request:
    {
        "kg_name": "Polifonia Organs",
        "kg_endpoint_url": "https://polifonia.disi.unibo.it/organs/sparql",
        "select_topk_graphs": false,
        "topk": 10,
        "pick_graphs_from_tail": false,
        "endpoint_type_checking": false
    }
    """
    queue = settings.void_processing_queue

    topk = request.topk
    kg_name = request.kg_name
    endpoint_url = request.kg_endpoint_url
    select_topk_graphs = request.select_topk_graphs
    pick_graphs_from_tail = request.pick_graphs_from_tail
    endpoint_type_checking = request.endpoint_type_checking
    specific_named_graphs = request.specific_named_graphs

    try:
        kg_name_formatted = kg_name.replace(" ", "_").lower()
        kg_endpoint_url_formatted = (
            endpoint_url.split("://")[1].replace(" ", "_").lower()
        )
        job = queue.enqueue(
            generate_void_task,
            kg_name=kg_name,
            endpoint_url=endpoint_url,
            job_id=f"void_{kg_name_formatted}_{kg_endpoint_url_formatted}",
            select_topk_graphs=select_topk_graphs,
            topk=topk,
            pick_graphs_from_tail=pick_graphs_from_tail,
            endpoint_type_checking=endpoint_type_checking,
            job_timeout=3600,  # 1 hour timeout for long-running void generation tasks
        )
        job_id = job.get_id()

        return JSONResponse(
            content={
                "message": "VOID description job queued for the uploaded endpoint",
                "job_id": job_id,
            }
        )
    except Exception as e:
        return JSONResponse(
            content={
                "message": "Error queuing the VOID description job, due to error: "
                + str(e),
                "job_id": None,
            },
            status_code=500,
        )


@app.post("/generate_shex", response_model=GenerateResponse)
async def generate_shex(
    request: GenerateShexRequest,
    settings: Annotated[ApplicationSettings, Depends(get_settings)],
):
    """Generate a ShEx file from a VOID description generated from a SPARQL endpoint and queue the job in the Redis queue.
    Returns the job ID.

    Example request:
    {
        "kg_name": "Polifonia Organs",
        "kg_endpoint_url": "https://polifonia.disi.unibo.it/organs/sparql",
    }
    """
    queue = settings.shex_processing_queue
    redis_conn = settings.redis_conn

    kg_name = request.kg_name
    kg_endpoint_url = request.kg_endpoint_url
    kg_name_formatted = kg_name.replace(" ", "_").lower()
    kg_endpoint_url_formatted = (
        kg_endpoint_url.split("://")[1].replace(" ", "_").lower()
    )
    redis_void_key = f"void_description_{kg_name_formatted}"

    void_content = redis_conn.get(redis_void_key)
    if not void_content:
        return JSONResponse(
            content={
                "message": f"VOID description not found for the KG: {kg_name}. Please generate the VOID description first.",
                "job_id": None,
            },
            status_code=404,
        )
    void_content_decoded = void_content.decode("utf-8")

    try:
        job = queue.enqueue(
            generate_shex_task,
            kg_name=kg_name,
            void_content=void_content_decoded,
            job_id=f"shex_{kg_name_formatted}_{kg_endpoint_url_formatted}",
            job_timeout=3600,  # 1 hour timeout for long-running shex generation tasks
        )
        job_id = job.get_id()

        return JSONResponse(
            content={
                "message": "SheX description job queued for the uploaded endpoint",
                "job_id": job_id,
            }
        )
    except Exception as e:
        return JSONResponse(
            content={
                "message": "Error queuing the SheX description job, due to error: "
                + str(e),
                "job_id": None,
            },
            status_code=500,
        )


@app.post("/generate_kg_sample", response_model=GenerateResponse)
async def generate_kg_sample(
    request: GenerateShexRequest,
    settings: Annotated[ApplicationSettings, Depends(get_settings)],
):
    """Generate a sample of a knowledge graph.
    Returns the job ID.

    Example request:
    {
        "kg_name": "Polifonia Organs",
        "kg_endpoint_url": "https://polifonia.disi.unibo.it/organs/sparql",
    }
    """
    queue = settings.sample_processing_queue

    kg_name = request.kg_name
    kg_endpoint_url = request.kg_endpoint_url

    try:
        kg_name_formatted = kg_name.replace(" ", "_").lower()
        kg_endpoint_url_formatted = (
            kg_endpoint_url.split("://")[1].replace(" ", "_").lower()
        )
        job = queue.enqueue(
            generate_kg_sample_task,
            kg_name=kg_name,
            endpoint_url=kg_endpoint_url,
            job_id=f"sample_{kg_name_formatted}_{kg_endpoint_url_formatted}",
            job_timeout=3600,  # 1 hour timeout for long-running sample generation tasks
        )
        job_id = job.get_id()

        return JSONResponse(
            content={
                "message": "KG sample generation job queued for the uploaded endpoint",
                "job_id": job_id,
            }
        )
    except Exception as e:
        return JSONResponse(
            content={
                "message": "Error queuing the KG sample generation job, due to error: "
                + str(e),
                "job_id": None,
            },
            status_code=500,
        )


@app.post("/status", response_model=GenerateResponse)
async def check_job_status(
    request: JobStatusRequest, settings: Annotated[ApplicationSettings, Depends(get_settings)]
):
    """Check the status of a job in the Redis queue.
    Returns the job status.

    Example request:
    {
        "job_id": "123e4567-e89b-12d3-a456-426614174000",
    }
    """
    redis_conn = settings.redis_conn
    job_id = request.job_id

    job = Job.fetch(job_id, connection=redis_conn)
    if not job.is_finished:
        if job.get_status() == "failed":
            return JSONResponse(
                content={
                    "message": "Job failed, check the logs for more information",
                    "job_id": job_id,
                },
                status_code=500,
            )
        else:
            return JSONResponse(
                content={
                    "message": f"Job is still in progress with job status: {job.get_status()}",
                    "job_id": job_id,
                },
                status_code=200,
            )
    else:
        return JSONResponse(
            content={
                "message": f"Job finished with job status: {job.get_status()}",
                "job_id": job_id,
            },
            status_code=200,
        )


@app.get("/get_kg_metadata")
async def get_kg_metadata(
    kg_name: str,
    kg_endpoint_url: str,
    settings: Annotated[ApplicationSettings, Depends(get_settings)],
):
    """Get the information of a knowledge graph.
    Returns the VoID and ShEX description of the knowledge graph.

    Example request:
    {
        "kg_name": "Polifonia Organs",
        "kg_endpoint_url": "https://polifonia.disi.unibo.it/organs/sparql",
    }
    """
    kg_name_formatted = kg_name.replace(" ", "_").lower()

    redis_conn = settings.redis_conn
    redis_void_key = f"void_description_{kg_name_formatted}"
    redis_shex_key = f"shex_description_{kg_name_formatted}"

    redis_void_content = redis_conn.get(redis_void_key)
    if not redis_void_content:
        return JSONResponse(
            content={
                "message": f"VOID description not found for the KG: {kg_name}. Please generate the VOID description using the /generate_void endpoint first.",
                "kg_name": kg_name,
                "redis_void_key": redis_void_key,
            },
            status_code=404,
        )
    void_content_decoded = redis_void_content.decode("utf-8")

    redis_shex_content = redis_conn.get(redis_shex_key)
    # return the partial response code since only void description is available
    if not redis_shex_content:
        return JSONResponse(
            content={
                "message": f"ShEx description not found for the KG: {kg_name}. Please generate the ShEx description using the /generate_shex endpoint first.",
                "kg_name": kg_name,
                "redis_shex_key": redis_shex_key,
                "void_content": void_content_decoded,
            },
            status_code=206,
        )
    shex_content_decoded = redis_shex_content.decode("utf-8")

    return JSONResponse(
        content={
            "message": f"Metadata of the KG: {kg_name} retrieved successfully",
            "kg_name": kg_name,
            "void_content": void_content_decoded,
            "shex_content": shex_content_decoded,
        },
        status_code=200,
    )


@app.post("/generate_kg_metadata")
async def generate_kg_metadata(
    request: GenerateShexRequest,
    settings: Annotated[ApplicationSettings, Depends(get_settings)],
):
    """Generate the metadata of a knowledge graph.
    Returns the metadata of the knowledge graph.

    Example request:
    {
        "kg_name": "Polifonia Organs",
        "kg_endpoint_url": "https://polifonia.disi.unibo.it/organs/sparql",
    }
    """
    kg_name = request.kg_name
    kg_endpoint_url = request.kg_endpoint_url

    kg_name_formatted = kg_name.replace(" ", "_").lower()
    kg_endpoint_url_formatted = (
        kg_endpoint_url.split("://")[1].replace(" ", "_").lower()
    )
    redis_conn = settings.redis_conn
    queue = settings.void_processing_queue

    try:
        void_desc_exists = redis_conn.exists(f"void_description_{kg_name_formatted}")
        shex_desc_exists = redis_conn.exists(f"shex_description_{kg_name_formatted}")
        if void_desc_exists and shex_desc_exists:
            return JSONResponse(
                content={
                    "message": f"Metadata of the KG: {kg_name} already generated.",
                    "kg_name": kg_name,
                },
                status_code=200,
            )

        existing_job = Job.fetch(
            f"kg_metadata_{kg_name_formatted}_{kg_endpoint_url_formatted}",
            connection=redis_conn,
        )
        return JSONResponse(
            content={
                "message": f"Job for generating metadata of the KG: {kg_name} is already in progress.",
                "job_id": existing_job.get_id(),
            },
            status_code=200,
        )
    except NoSuchJobError:
        logging.info(
            f"Job for generating metadata of the KG: {kg_name} is not in progress. Will start a new job."
        )

    try:
        job = queue.enqueue(
            generate_kg_metadata_task,
            kg_name=kg_name,
            endpoint_url=kg_endpoint_url,
            job_id=f"kg_metadata_{kg_name_formatted}_{kg_endpoint_url_formatted}",
            job_timeout=3600,  # 1 hour timeout for long-running metadata generation tasks
        )
        job_id = job.get_id()
        return JSONResponse(
            content={
                "message": f"Metadata of the KG: {kg_name} generated successfully",
                "job_id": job_id,
            },
            status_code=200,
        )
    except Exception as e:
        return JSONResponse(
            content={
                "message": f"Error generating metadata for the KG: {kg_name}: {str(e)}",
                "kg_name": kg_name,
            },
            status_code=500,
        )


@app.post("/check_num_triplets")
async def check_num_triplets(
    request: GenerateShexRequest,
    settings: Annotated[ApplicationSettings, Depends(get_settings)],
):
    """Check the number of triplets in a knowledge graph.
    Returns the number of triplets by running a simple SPARQL query against the endpoint.

    Example request:
    {
        "kg_name": "Polifonia Organs",
        "kg_endpoint_url": "https://polifonia.disi.unibo.it/organs/sparql",
    }
    """
    kg_name = request.kg_name
    kg_endpoint_url = request.kg_endpoint_url

    if not check_sparql_endpoint(kg_endpoint_url):
        return JSONResponse(
            content={
                "message": f"Invalid SPARQL endpoint URL for the KG: {kg_name}",
                "kg_name": kg_name,
                "kg_endpoint_url": kg_endpoint_url,
            },
            status_code=400,
        )

    try:
        response = requests.get(
            kg_endpoint_url,
            params={"query": TRIPLET_COUNT_QUERY, "format": "json"},
            headers={"Accept": "application/sparql-results+json"},
            timeout=30,
        )
        response.raise_for_status()
        result_data = response.json()
        # Extract the count from SPARQL JSON results format
        bindings = result_data["results"]["bindings"]
        if not bindings:
            raise ValueError("No results returned from SPARQL query")
        live_num_triplets = int(bindings[0]["count"]["value"])
    except Exception as e:
        return JSONResponse(
            content={
                "message": f"Error checking the number of triplets for the KG: {kg_name}, due to error: {e}",
                "kg_name": kg_name,
                "kg_endpoint_url": kg_endpoint_url,
            },
            status_code=500,
        )

    redis_conn = settings.redis_conn
    kg_name_formatted = kg_name.replace(" ", "_").lower()
    redis_num_triplets_key = f"num_triplets_{kg_name_formatted}"

    num_triplets = redis_conn.get(redis_num_triplets_key)
    if not num_triplets:
        redis_conn.set(redis_num_triplets_key, live_num_triplets)
        return JSONResponse(
            content={
                "message": f"Number of triplets not found for the KG: {kg_name}. Caching the number of triplets to: {live_num_triplets}.",
                "kg_name": kg_name,
                "num_triplets": live_num_triplets,
            },
            status_code=200,
        )
    num_triplets_decoded = int(num_triplets.decode("utf-8"))

    if live_num_triplets != num_triplets_decoded:
        return JSONResponse(
            content={
                "message": f"Number of triplets for the KG: {kg_name} is: {live_num_triplets} and different from the cached value: {num_triplets_decoded}. Updating the cached value, please run /generate_void and /generate_shex endpoints again.",
                "kg_name": kg_name,
                "num_triplets": live_num_triplets,
            },
            status_code=200,
        )
    return JSONResponse(
        content={
            "message": f"Number of triplets for the KG: {kg_name} is: {num_triplets_decoded} and same as before.",
            "kg_name": kg_name,
            "num_triplets": num_triplets_decoded,
        },
        status_code=200,
    )
