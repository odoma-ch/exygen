
import io
import logging
from typing import Optional
from fastapi.templating import Jinja2Templates
from rdflib import Graph, Namespace, Literal, URIRef
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi import FastAPI, Request, Form, Depends, Response

import database
import helper_methods

app = FastAPI()
logging.getLogger().setLevel(logging.INFO)
templates = Jinja2Templates(directory="templates")

BASE_URI = "http://example.org/question-kg-linker/"
QKL = Namespace(BASE_URI)


@app.on_event("startup")
def on_startup():
    database.init_db()


@app.get("/")
async def read_root(request: Request):
    """Homepage with submission forms."""
    return templates.TemplateResponse("index.html", {"request": request})


@app.post("/submit_question")
async def submit_question(
    kg_endpoint: str = Form(...),
    nl_question: str = Form(...)
):
    """Handles submission of NL question + KG endpoint (SPARQL optional/later)."""
    try:

        if not helper_methods.check_sparql_endpoint(kg_endpoint):
            return JSONResponse({"status": "error", "message": "Invalid SPARQL endpoint"}, status_code=400)

        database.insert_submission(kg_endpoint=kg_endpoint, nl_question=nl_question, sparql_query=None)
        return JSONResponse({"status": "success", "message": "Natural language question submitted successfully"})
    except Exception as e:
        logging.info(f"Error submitting question: {e}")
        return JSONResponse({"status": "error", "message": str(e)}, status_code=400)


@app.post("/submit_query")
async def submit_query(
    kg_endpoint: str = Form(...),
    nl_question: str = Form(...),
    sparql_query: str = Form(...)
):
    """Handles submission of NL question + SPARQL query + KG endpoint."""
    try:

        if not helper_methods.check_sparql_endpoint(kg_endpoint):
            return JSONResponse({"status": "error", "message": "Invalid SPARQL endpoint"}, status_code=400)
        if not helper_methods.validate_sparql_query(sparql_query):
            return JSONResponse({"status": "error", "message": "Invalid SPARQL query"}, status_code=400)

        database.insert_submission(kg_endpoint=kg_endpoint, nl_question=nl_question, sparql_query=sparql_query)
        return JSONResponse({"status": "success", "message": "SPARQL query submitted successfully"})
    except Exception as e:
        logging.info(f"Error submitting query: {e}")
        return JSONResponse({"status": "error", "message": str(e)}, status_code=400)


@app.get("/list")
async def list_kglite_endpoints(request: Request):
    """Lists unique KG endpoints with submissions."""
    kg_endpoints = database.get_unique_kg_endpoints()
    return templates.TemplateResponse("index.html", {"request": request, "kg_endpoints": kg_endpoints})


@app.get("/list/{kg_endpoint:path}")
async def list_submissions_for_kg(request: Request, kg_endpoint: str):
    """Lists all submissions for a specific KG endpoint."""
    submissions = database.get_submissions_by_kg(kg_endpoint)
    return JSONResponse(content=submissions)


@app.get("/export")
async def export_submissions_rdf():
    """Exports all submissions as RDF (Turtle format)."""
    all_submissions = database.get_all_submissions()

    graph = Graph()
    # bind the namespace to the graph
    graph.bind("qkl", QKL)

    for sub in all_submissions:
        # Create a unique URI for each submission using its ID
        submission_uri = QKL[f"submission_{sub['id']}"]

        # Add triples
        graph.add((submission_uri, QKL.targetsKG, URIRef(sub['kg_endpoint'])))
        graph.add((submission_uri, QKL.nlQuestion, Literal(sub['nl_question'])))

        if sub['sparql_query']: # Only add SPARQL triple if it exists
            graph.add((submission_uri, QKL.sparqlQuery, Literal(sub['sparql_query'])))

    # Serialize the graph to Turtle format
    rdf_data = graph.serialize(format="turtle")

    # Return as a response with the correct media type
    # Use io.BytesIO to wrap the string if serialize returns bytes, or handle accordingly
    if isinstance(rdf_data, str):
         rdf_data_bytes = rdf_data.encode("utf-8")
    else:
         rdf_data_bytes = rdf_data

    return Response(content=rdf_data_bytes, media_type="text/turtle")
