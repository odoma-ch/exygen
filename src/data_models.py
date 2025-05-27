from typing import Optional
from pydantic import BaseModel
from fastapi import UploadFile, File, Form


class GenerateVoidRequest(BaseModel):
    """Request body for generating a VOID file"""
    file: Optional[UploadFile] = File(None)
    endpoint_url: Optional[str] = Form(None)
    test_file_mode: bool = Form(False)
    select_topk_graphs: Optional[bool] = Form(False)
    topk: Optional[int] = Form(10)


class GenerateShexRequest(BaseModel):
    """Request body for generating a SHEx file"""
    void_filepath: str
