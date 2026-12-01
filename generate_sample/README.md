## Representative sampling:

- To run a command to generate a representative sample from a SPARQL endpoint, you can look at the `get_sample.py` module.
- Before you run against any of the other commands, install the libraries: `pip install -r requirements.txt`
- One needs to assign 4 environmental variables which are:
    - `CHOOSE_BY_WEIGHTS`: assign weights to the nodes on each hop such that the ones which are visited are assigned lesser, `prune_percentage` parameter can be used to prune a certain number of nodes 
    - `SELECTIVELY_CHOOSE_BY_DEGREE`: filter or give preference nodes to the node with high degree on each hop
    - `SELECTIVELY_CHOOSE_BY_SIMILARITY`: filter out the nodes on each by semantic similarity
    - `HYBRID_SEMANTIC_AND_DEGREE`: filter out the nodes on each hop by semantic similarity and if they possess high degree
- Here is a description of all the parameters which you can play around with to get a representative sample (which can be used to generate VoID and SHeX)
    - `endpoint`: the SPARQL endpoint which you want to get a representative sample of.
    - `num_nodes`: the number of nodes which you would like to randomly start the walk with
    - `batch`: the batch in which number of nodes should be split in (for e.g. 40 with a batch size of 2 will do two random walks parallely across 20 nodes)
    - `depth`: number of hops we should take from each starting node
    - `top_n`: on each hop, the number of nodes which should be taken into consideration sorted by the highest degrees.
    - `offset`: batch querying parameter, for offset set to N means that the query to find the degree of those N nodes will be searched together.
    - `similarity_threshold`: the similarity threshold is a parameter between 0 and 1 to filter to filter out the nodes which have a semantic similarity less than the threshold.
    - `query_type`: different type of SPARQL query which can be used to get the random node generation
        - the `less_random` query is the only one which works for OpenCitations Meta.
    - `prune_percentage`: what percentage of the parameters you would like to get rid of at each hop with regards to the probability assigned to them if they are visited or not. the value should be between 0 and 1.
    - `sample_low_degree_nodes`: boolean flag which when set to true would mean to take the nodes which also have lower degree (in simple words, not only take the nodes with the highest degree but also the lowest one)
    - `output_filename`: path where the extracted triplets in a turtle file will be stored.

- Here are some example commands which we have run against GESIS and OpenCitations Meta knowledge graphs to get some representative samples:

    - For GESIS:
        ```
        export CHOOSE_BY_WEIGHTS=True HYBRID_SEMANTIC_AND_DEGREE=False SELECTIVELY_CHOOSE_BY_DEGREE=False SELECTIVELY_CHOOSE_BY_SIMILARITY=False && python generate_sample/get_sample.py --num_nodes 40 --batch_size 40 --query_type "random" --depth 2 --output_filename "samples/gesis_2_40_PP=0.25.ttl" --prune_percentage 0.25 --endpoint "https://data.gesis.org/gesiskg/sparql"
        ```

    - For OpenCitations Meta:
        ```
        export CHOOSE_BY_WEIGHTS=True HYBRID_SEMANTIC_AND_DEGREE=False SELECTIVELY_CHOOSE_BY_DEGREE=False SELECTIVELY_CHOOSE_BY_SIMILARITY=False && python generate_sample/get_sample.py --num_nodes 20 --batch_size 2 --query_type "less_random" --depth 2 --output_filename "samples/opencitations_meta_2_20_PP=0.25.ttl" --prune_percentage 0.25 --endpoint "https://sparql.opencitations.net/meta" --ablation_mode --file_suffix opencitations
        ```
