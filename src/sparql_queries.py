SPARQL_QUERY_GET_CLASS_PROPERTY_DATATYPE = """
SELECT ?class ?property ?datatype ?objectClass
WHERE {
  { ?classDataset a void:Dataset ;
                 void:class ?class .
  }

  OPTIONAL {
    ?propertyPartition a void:Dataset ;
                      void:property ?property .

    OPTIONAL {
      ?classDataset void:propertyPartition ?propertyPartition .
      ?classDataset void:class ?class .
    }

    OPTIONAL {
      ?propertyPartition void_ext:datatypePartition ?datatypePartition .
      ?datatypePartition void_ext:datatype ?datatype .
    }
    
    OPTIONAL {
      ?propertyPartition void:classPartition ?objectClassPartition .
      ?objectClassPartition void:class ?objectClass .
    }
  }
}
"""

OPTIMIZED_SPARQL_QUERY_GET_CLASS_PROPERTY_DATATYPE = """
SELECT ?class ?property ?datatype ?objectClass
WHERE {
  # Get classes from datasets
  ?classDataset a void:Dataset ;
               void:class ?class .
  
  # Optional property information
  OPTIONAL {
    ?classDataset void:propertyPartition ?propertyPartition .
    ?propertyPartition a void:Dataset ;
                      void:property ?property .
    
    # Optional datatype information
    OPTIONAL {
      ?propertyPartition void_ext:datatypePartition ?datatypePartition .
      ?datatypePartition void_ext:datatype ?datatype .
    }
    
    # Optional object class information
    OPTIONAL {
      ?propertyPartition void:classPartition ?objectClassPartition .
      ?objectClassPartition void:class ?objectClass .
    }
  }
}
"""


SPARQL_QUERY_TO_GET_CITIES_AND_COUNTRIES = """
SELECT DISTINCT ?city ?cityLabel ?country ?countryLabel
WHERE {
  {
    ?city rdf:type dbo:City .
  } UNION {
    ?city rdf:type dbo:Settlement .
  } UNION {
    ?city rdf:type dbo:Town .
  }

  ?city dbo:country ?country .

  ?city rdfs:label ?cityLabel .
  ?country rdfs:label ?countryLabel .

  FILTER(LANG(?cityLabel) = "en")
  FILTER(LANG(?countryLabel) = "en")

  ?country rdf:type dbo:Country .
}
ORDER BY ?countryLabel ?cityLabel
"""
