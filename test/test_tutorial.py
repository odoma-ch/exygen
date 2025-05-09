import os
import logging

from rdflib import Namespace
from pyshex import ShExEvaluator, PrefixLibrary

from src.helper_methods import convert_trig_to_turtle

logging.getLogger().setLevel(logging.INFO)

current_dir = os.getcwd()
trig_file = f"{current_dir}/test/artifacts/data/tutorial.trig"
turtle_file = f"{current_dir}/test/artifacts/data/tutorial.ttl"

# convert the trig file to a turtle file (for normalizing the data)
convert_trig_to_turtle(trig_file, turtle_file)
logging.info(f"Converted {trig_file} to {turtle_file}")

with open(turtle_file, "r", encoding="utf-8") as file:
    rdf = file.read()

shex_filename = f"{current_dir}/test/artifacts/shex/shex_result_2025-05-08T17-08-37.txt"
with open(shex_filename, "r", encoding="utf-8") as file:
    schema = file.read()

namespace_type = "https://example.org/void-generator/test/schema#"
SCHEMA = Namespace(namespace_type)
start_node = SCHEMA.Apple

focus_nodes = ["https://example.org/void-generator/test/fruits#red_apple"]

for result in ShExEvaluator(
    rdf=rdf,
    schema=schema, 
    focus=focus_nodes, 
    start=start_node
).evaluate():

    logging.info(f"{result.focus}: {'Passing' if result.result else 'Failing'}")
    if not result.result:
        logging.error(result.reason)

# remove the file artifact for data normalization
os.remove(f"{current_dir}/test/artifacts/data/tutorial.ttl")
