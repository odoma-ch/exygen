Command to run:


- python generate_sample/get_sample.py --output_filename "samples/rs_gesis_semantic_nodes_10_parallel_10.ttl" --num_nodes 10 --endpoint "https://data.gesis.org/gesiskg/sparql"


Method 1 (xp): Random nodes, depth 2, parallel 10
Method 2 (yp): High degree nodes, depth 2, parallel 10
Method 3 (zp): Semantic similarity, depth 2, parallel 10

Number of triples:

1) 454,584
2) 127,960 (182,924 with)
3) 112,683 

Time taken:

1) 00:44
2) 03:49
3) 02:11:00 (not optimized batch size, take into account - can atleast be reduced 2-4x)

Number of predicates:

1) 91
2) 87 (with parallel random nodes 20: 97)
3) 78

Comments:

1) Number of queries for random nodes is substantially higher than the other two methods. Meaning that we can take down the service for large number of triplets.
2) intersection of predicates of method 1 and method 2: 74 (element in method 2 exclusively: 9 < element in method 1 exclusively: 13) 
3) intersection of predicates of method 1 and method 3: 74 (element in method 3 exclusively: 1 < element in method 1 exclusively: 14)
4) intersection of predicates of method 2 and method 3: 78 (element in method 3 exclusively: 9 < element in method 2 exclusively: 18)