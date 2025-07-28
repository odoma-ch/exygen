
## Notes on installing on getting new RDF data dumps, running the `void-generator` library and testing

- Tool to get some small Wikidata dumps to play around: `https://wdumps.toolforge.org/dumps` 
    - Wdumps works although it takes quite long time and building interface 
    - or if you want to use DBPedia use the query in `https://dbpedia.org/sparql` (to test) and then use the following script to run and download it as an RDF.
- Different linked data formats: https://medium.com/wallscope/understanding-linked-data-formats-rdf-xml-vs-turtle-vs-n-triples-eb931dbe9827
- Install maven: (https://maven.apache.org/install.html)
    - on mac, take the following steps:
        - `brew install maven`
        - `mvn clean package` (to build a target)
- rdflib python representation is quite slow: https://rdflib.readthedocs.io/en/stable/_modules/rdflib/void.html (Does two passes of a big graph)
- to run `void-generator` (https://github.com/JervenBolleman/void-generator/blob/62576f81d6a36a1e5da83e4cd560613153032666/src/main/java/swiss/sib/swissprot/servicedescription/Generate.java#L131):
    - `-r`: endpoint to query void generator
    - `--void-file`: where to store the void file
    - `--iri-of-void`: start with https://{data_type}.{domain_name}.org/.well-know/void#

- Base query:
    ```
    java -jar target/void-generator-*-uber.jar -r https://data.gesis.org/gesiskg/sparql \
    --void-file /tmp/test-gesis.ttl \
    --iri-of-void 'https://rdf.gesis.org/.well-known/void#'
    ```

    ```
    java -jar target/void-generator-*-uber.jar \
    --from-test-file=src/test/resources/tutorial.trig \
    --void-file=test-out.ttl \
    --iri-of-void="https://example.org/test/.well-known/void" \
    --repository="https://example.org/sparql"
    ```

- Add debug JAR flags before the command:
```
-Dorg.slf4j.simpleLogger.defaultLogLevel=debug \
-Dorg.slf4j.simpleLogger.showDateTime=true \
-Dorg.slf4j.simpleLogger.log.org.apache=info \
```

For example an example query for debugging could be:

    ```
    java -Dorg.slf4j.simpleLogger.defaultLogLevel=debug \
    -Dorg.slf4j.simpleLogger.showDateTime=true \
    -Dorg.slf4j.simpleLogger.log.org.apache=info \
    -jar target/void-generator-*-uber.jar \
    -r https://bso.swissartresearch.net/sparql \
    --optimize-for 'qlever' \
    --void-file /tmp/void-sbo.ttl \
    --iri-of-void 'https://rdf.oc-meta.org/.well-known/void#' \
    --max-concurrency 200
    ``` (appending `> app.log 2>&1` this as suffix would add logs to the app.log file.)


 java -Dorg.slf4j.simpleLogger.defaultLogLevel=debug \
    -Dorg.slf4j.simpleLogger.showDateTime=true \
    -Dorg.slf4j.simpleLogger.log.org.apache=info \
    -jar target/void-generator-*-uber.jar \
    --from-test-file=/Users/hdsingh/ques-to-kg/representative_sample_found.trig \
    --void-file=/tmp/test-rsf.ttl \
    --iri-of-void="https://example.org/test/.well-known/void" \
    --repository="https://example.org/sparql"

- To install JPype: `uv pip install JPype1`
- Also important link for measuring the availibility for libraries: `https://rsewiki.liacs.nl/calling_java_from_python#jcc`
- PySHeX example (for testing shex against real world triples): `https://github.com/hsolbrig/PyShEx/blob/master/notebooks/school_example.ipynb`