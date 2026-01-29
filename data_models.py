from typing import Optional
from pydantic import BaseModel


class Request(BaseModel):
    endpoint_url: str


class GenerateVoidRequest(BaseModel):
    kg_name: str
    kg_endpoint_url: str
    select_topk_graphs: Optional[bool] = False
    topk: Optional[int] = 10
    pick_graphs_from_tail: Optional[bool] = False
    endpoint_type_checking: Optional[bool] = True


class GenerateResponse(BaseModel):
    message: str
    job_id: str


class GenerateShexRequest(BaseModel):
    kg_name: str
    kg_endpoint_url: str


class JobStatusRequest(BaseModel):
    job_id: str
