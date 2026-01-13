import uuid
import random
from pydantic import BaseModel
from typing import List, Optional
from fastapi.responses import JSONResponse
from fastapi import FastAPI, HTTPException, Depends

import time
from rq import Queue
from rq.job import Job
from redis import Redis
from typing import Annotated
from functools import lru_cache

from config import ApplicationSettings
from tasks import generate_void_task, generate_shex_task


app = FastAPI(
    title="Exygen API",
    description="Exygen API for generating VOID and ShEx files from SPARQL endpoints",
    version="1.0.0"
)

class KnowledgeGraph(BaseModel):
    id: str # uuid
    name: str
    sparql_endpoint: str

    class Config:
        json_schema_extra = {
            "example": {
                "id": "123e4567-e89b-12d3-a456-426614174000",
                "name": "GESIS",
                "sparql_endpoint": "https://example.com/sparql",
            }
        }


class Request(BaseModel):
    endpoint_url: str


class GenerateVoidRequest(BaseModel):
    kg_name: str
    kg_endpoint_url: str
    select_topk_graphs: Optional[bool] = False
    topk: Optional[int] = 10
    pick_graphs_from_tail: Optional[bool] = False
    endpoint_type_checking: Optional[bool] = False


class GenerateResponse(BaseModel):
    message: str
    job_id: str


class GenerateShexRequest(BaseModel):
    kg_name: str
    kg_endpoint_url: str


graphs_db = []


@lru_cache
def get_settings():
    return ApplicationSettings()


@app.post("/generate_void", response_model=GenerateResponse)
async def generate_void(request: GenerateVoidRequest, settings: Annotated[ApplicationSettings, Depends(get_settings)]):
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
    
    try:
        job = queue.enqueue(
            generate_void_task, 
            kg_name=kg_name, 
            endpoint_url=endpoint_url, 
            select_topk_graphs=select_topk_graphs,
            topk=topk, pick_graphs_from_tail=pick_graphs_from_tail, 
            endpoint_type_checking=endpoint_type_checking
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
                "message": "Error queuing the VOID description job, due to error: " + str(e),
                "job_id": None,
            },
            status_code=500,
        )


@app.post("/generate_shex", response_model=GenerateResponse)
async def generate_shex(request: GenerateShexRequest, settings: Annotated[ApplicationSettings, Depends(get_settings)]):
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
            void_content=void_content_decoded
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
                "message": "Error queuing the SheX description job, due to error: " + str(e),
                "job_id": None,
            },
            status_code=500,
        )


@app.get("/status/{job_id}")
async def get_job_status(job_id: str, settings: Annotated[ApplicationSettings, Depends(get_settings)]):
    """Get the status of a job in the Redis queue.
    Returns the job status.

    Example request:
    {
        "job_id": "123e4567-e89b-12d3-a456-426614174000",
    }
    """
    redis_conn = settings.redis_conn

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
