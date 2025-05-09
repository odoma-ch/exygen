from rdflib import Graph, ConjunctiveGraph


def convert_trig_to_turtle(trig_file_path: str, turtle_file_path: str) -> None:
    """
    Convert a TriG file to a Turtle file.

    Args:
        trig_file_path (str): The path to the TriG file.
        turtle_file_path (str): The path to the Turtle file.
    """
    # create a ConjunctiveGraph for handling TriG (which can contain multiple graphs)
    g = ConjunctiveGraph()
    g.parse(trig_file_path, format="trig")

    single_graph = Graph()
    for s, p, o, _ in g.quads():
        single_graph.add((s, p, o))

    turtle_data = single_graph.serialize(format="turtle")
    
    with open(turtle_file_path, "w", encoding="utf-8") as file:
        file.write(turtle_data)
