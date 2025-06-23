RANDOMIZED_NODE_SELECTION_QUERY = """
PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>

SELECT DISTINCT ?node WHERE {{
  ?node a ?type .
  BIND(SHA512(CONCAT(str(?node), str(RAND()))) as ?random)
}}
ORDER BY ?random
LIMIT {num_nodes}
"""

LESS_RANDOMIZED_NODE_SELECTION_QUERY = """
PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>

SELECT DISTINCT ?node WHERE {
  {
    SELECT ?node WHERE {
      ?node a ?type .
      BIND(RAND() AS ?random)
    }
    ORDER BY ?random
    LIMIT 10
  }
}
"""

TRIPLET_COUNT_QUERY = """
SELECT (COUNT(*) AS ?count) WHERE {
  ?s ?p ?o .
}
"""