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
    pick_graphs_from_tail: Optional[bool] = Form(False)
    endpoint_type_checking: Optional[bool] = Form(False)


class GenerateShexRequest(BaseModel):
    """Request body for generating a SHEx file"""

    void_filepath: str
