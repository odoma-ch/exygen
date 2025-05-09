from typing import Optional
from pydantic import BaseModel
from fastapi import UploadFile


class GenerateVoidRequest(BaseModel):
    """Request body for generating a VOID file"""
    file: Optional[UploadFile] = None
    endpoint_url: Optional[str] = None
    test_file_mode: bool = False


class GenerateShexRequest(BaseModel):
    """Request body for generating a SHEx file"""
    void_filepath: str
