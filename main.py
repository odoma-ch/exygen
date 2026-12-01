import os
import uuid
import shutil
import logging
import tldextract
from pathlib import Path
from fastapi.responses import JSONResponse
from fastapi import FastAPI, Depends, HTTPException, File, Form, UploadFile

from src.generate_void import run_generator
from src.helper_methods import check_sparql_endpoint
from src.data_models import GenerateVoidRequest, GenerateShexRequest

from src.shex_converter import extract_shex_from_void
from src.shex_printer import dict_to_shex_str


app = FastAPI()


@app.post("/generate-void")
async def generate_void(
    file: UploadFile = File(None),
    test_file_mode: bool = Form(False),
    endpoint_url: str = Form(None),
    select_topk_graphs: bool = Form(False),
    topk: int = Form(10),
    pick_graphs_from_tail: bool = Form(False),
    endpoint_type_checking: bool = Form(False),
    specific_named_graphs: list[str] = Form(None),
):
    """Generate a VOID file from an RDF file or a SPARQL endpoint"""
    request_id = str(uuid.uuid4())
    test_file_mode = test_file_mode

    if test_file_mode:
        if not file:
            raise HTTPException(
                status_code=400,
                detail="No file uploaded. In test_file_mode, an RDF file must be provided.",
            )

        suffix = Path(file.filename).suffix
        data_filepath = f"/tmp/void_{request_id}{suffix}"
        with open(data_filepath, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        logging.info(f"Running generator with test_file_mode: {test_file_mode}")
        void_filename = await run_generator(test_file_mode=True, filepath=data_filepath, specific_named_graphs=specific_named_graphs)
        os.remove(data_filepath)
        return JSONResponse(
            content={
                "message": "VOID description generated from uploaded file",
                "request_id": request_id,
                "void_filepath": void_filename,
            }
        )

    else:
        if not endpoint_url:
            raise HTTPException(
                status_code=400,
                detail="No endpoint URL provided. In endpoint mode, an endpoint URL must be provided.",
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

        return JSONResponse(
            content={
                "message": "VOID description generated from uploaded endpoint",
                "request_id": request_id,
                "void_filepath": void_filename,
            }
        )


@app.post("/generate-shex")
async def generate_shex(request: GenerateShexRequest):
    """Generate a ShEX file from a VOID file"""
    void_filepath = request.void_filepath

    class_property_dict, additional_information, namespaces_list = (
        extract_shex_from_void(void_filepath)
    )
    shex_str = dict_to_shex_str(
        class_property_dict,
        namespaces_list,
        with_prefixes=True,
        save_shex_to_file=False,
    )

    return JSONResponse(
        content={
            "message": "SHEx description generated from VOID file",
            "shex_str": shex_str,
        }
    )
