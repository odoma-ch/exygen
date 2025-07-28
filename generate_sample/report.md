We test our sampling on 78 different test configuration for sampling the OpenCitations Meta knowledge graph, evaluating the trade offs between execution time, data coverage and sampling quality. The tests explore various parameters including parallelization, node selection strategies, depth traversal, and pruning mechanisms.

For a more detailed and for all the JSON ablation keys, one can look here: `generate_sample/ablation_logs/results/opencitations_meta.json`


## Test Configuration Overview (for 10/78 tests)

- A fixed random set of 10, 20, 40, 80 random nodes was selected for all the tests to make them more deterministic.
- Batch of 2 random nodes was used to query the graph at the same time, batch could not be increased due to constraints on the endpoint.
- Brute force approach: means look at all neighbors at every hop
- High Degree approach: looks at all the neighbors and then filters them by taking the N with the highest degree.
- Semantic similarity approach: looks at all the neighbors and then filters them out by similarity threshold.

- Number of predicates associated with:
    - `http://xmlns.com/foaf/0.1/name`: 40,836,953
    - `http://purl.org/dc/terms/modified`: 736
    - `http://purl.org/dc/terms/created`: 736

| Test | Nodes | Depth | Pruning | Strategy                 | Time (min) | Unique Triplets | Predicates not extracted                             |
|------|-------|-------|---------|--------------------------|------------|-----------------|------------------------------------------------------|
| 1    | 10    | 1     | 50%     | Brute force              | 0.3        | 61              | 34 (largest: http://xmlns.com/foaf/0.1/name)         |
| 2    | 20    | 2     | 50%     | Brute force              | 5.0        | 251,302         | 32 (largest: http://xmlns.com/foaf/0.1/name)         |
| 3    | 40    | 2     | 0%      | Brute force              | 5.2        | 801,331         | 32 (largest: http://purl.org/dc/terms/modified)      |
| 4    | 40    | 2     | 25%     | Brute force              | 6.4        | 250,480         | 32 (largest: http://purl.org/dc/terms/modified)      |
| 5    | 20    | 2     | 50%     | Top 10 degree nodes      | 36.8       | 251,302         | 32 (largest: http://purl.org/dc/terms/modified)      |
| 6    | 40    | 2     | 75%     | Top 10 degree nodes      | 22.1       | 261,230         | 32 (largest: http://purl.org/dc/terms/modified)      |
| 7    | 80    | 2     | 75%     | Top 20 degree nodes      | 22.1       | 202,034         | 32 (largest: http://purl.org/dc/terms/modified)      |
| 8    | 20    | 2     | 50%     | Sim < 0.8, no degree     | 3.4        | 200,335         | 32 (largest: http://purl.org/dc/terms/created)       |
| 9    | 20    | 2     | 50%     | Sim < 0.8, degree=10     | 33.5       | 200,170         | 32 (largest: http://purl.org/dc/terms/modified)      |
| 10   | 20    | 2     | 25%     | Sim < 0.8                | 7.4        | 351,283         | 32 (largest: http://purl.org/dc/terms/modified)      |



**Key Findings**:
- **Optimal Configuration**: Depth of 2, and random nodes being between 20-40, pruning between 50-75% (based on visits already)
- **Depth Impact**: Increasing depth from 2 to 3 dramatically increases both time and also the samples (but the number of predicates do not change).
- **Parallelization Benefits**: Higher node counts with proper pruning (around 50%) significantly improves efficiency on time, but captures same number of predicates.
- **Degree calculation**: Taking into account degree does not lead to more triplets, in cases where the graphs are constrained it might increase the time to find the representative sample.
- **Semantic similarity**: Choosing neighbors on each hop with semantic similarity instead of degree and brute force leads also to good results with slightly less number of triplets. Although, it should be kept in mind that it is a more costly approach due to deployment/use of an embedding model.
- Another knowledge graph, which we tested on was EHRI (as data was asked for third party), brute force method with pruning was used which captured more than 80% of the predicates.

## Smaller experiment for GESIS:

- We have removed test 1, 5 and 9 due to taking more time or less diversity of triplets.
- Offset for degree experiment is 50 since GESIS API is more accommodating.
- Number of predicates associated with:
    - `https://data.gesis.org/gesiskg/schema/variableType`: 30,676
    - `https://data.gesis.org/gesiskg/schema/variableInterviewInstructions`: 251971
    - `https://data.gesis.org/gesiskg/schema/altId`: 50379
    - `https://data.gesis.org/gesiskg/schema/linksLabel`: 4125
    - `https://data.gesis.org/gesiskg/schema/tags`: 408444


| Test | Nodes | Depth | Pruning | Strategy                 | Time (min) | Unique Triplets | Predicates not extracted                                                               |
|------|-------|-------|---------|--------------------------|------------|-----------------|----------------------------------------------------------------------------------------|
| 1    | 40    | 2     | 50%     | Brute force              | 6.4        | 277,649         | 71 (largest: https://data.gesis.org/gesiskg/schema/variableType)                       |
| 2    | 60    | 2     | 50%     | Brute force              | 12.0       | 316,811         | 70 (largest: https://data.gesis.org/gesiskg/schema/variableType)                       |
| 3    | 80    | 2     | 50%     | Brute force              | 17.1       | 316,811         | 69 (largest: https://data.gesis.org/gesiskg/schema/variableType)                       |
| 4    | 40    | 2     | 50%     | Semantic < 0.8           | 5.1        | 214,972         | 64 (largest: https://data.gesis.org/gesiskg/schema/variableType)                       |
| 5    | 60    | 2     | 50%     | Semantic < 0.8           | 8.4        | 373, 242        | 68 (largest: https://data.gesis.org/gesiskg/schema/variableType)                       |
| 6    | 40    | 2     | 25%     | Semantic < 0.8           | 31.4       | 1,338,434       | 70 (largest: https://data.gesis.org/gesiskg/schema/variableInterviewInstructions)      |
| 7    | 40    | 2     | 60%     | TopN=15, low 15 degree   | 3.3        | 264,037         | 71 (largest: https://data.gesis.org/gesiskg/schema/variableInterviewInstructions)      |
| 8    | 50    | 2     | 50%     | TopN=20, low 20 degree   | 8.3        | 337,868         | 64 (largest: https://data.gesis.org/gesiskg/schema/linksLabel)                         |
| 9    | 40    | 2     | 40%     | TopN=20, low 20 degree   | 27.1       | 1,046,886       | 71 (largest: https://data.gesis.org/gesiskg/schema/tags)                         |


- Did some more experiments such as:
    - with depth: 2, degree top_n: 15, offset: 50, num_nodes: 40, prune_percentage: 0.50 (the runtime > 2 hours, so abandoned)
    - same as 7 but with pruning to be 50% (on multiple tries leads to similar results)
    - with depth: 3, with basically any setting it takes too long even with pruning of 0.75
    - increasing the number of nodes for the degree sampling does give better coverage for predicates but can take more time
