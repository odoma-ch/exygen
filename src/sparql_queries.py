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
