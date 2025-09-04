from dataclasses import dataclass
from pydantic import BaseModel, Field


@dataclass
class ContextSchema:
    sparql_endpoint: str
    shex_prefixes: str

class ShexRetrieverInput(BaseModel):
    question: str = Field(description="The question to search for in the vectorstore")

class SPARQLValidationInput(BaseModel):
    query: str = Field(description="The sparql query to validate")
