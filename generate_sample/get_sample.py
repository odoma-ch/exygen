from tqdm import tqdm
from rdflib import URIRef
from datetime import datetime


from methods import (
  get_neighbors, get_neighbors_based_on_semantics, get_degree_of_nodes,
  triples_to_turtle
)


depth = 2
representative_sample_found = []
selectively_choose_by_degree = False
selectively_choose_by_similarity = True

start_time = datetime.now()

node_counter = 0
for node in random_nodes: # (max calls: 10)
  print(f"Node {node} with type: {type(node)} is starting")
  walks = set()
  walks.add(node)

  for i in range(depth): # (max calls: depth == 10):

    walks_copy = list(walks.copy())
    print(f"\n\nUpdated walks: {len(walks_copy)} with depth: {i}, nodes_completed: {node_counter}\n\n")

    for node_index in tqdm(range(len(walks_copy))): 
      node = walks_copy[node_index]
      neighbors = get_neighbors(node)
      print(f"Node {node} has {len(neighbors)} neighbors")

      if len(neighbors) > 0:
        walks.remove(node)
        representative_sample_found.extend(neighbors)

        # pick the nodes with the highest degree
        if selectively_choose_by_degree: 
          selected_neighbors_for_walk = get_degree_of_nodes(neighbors)
          for n in selected_neighbors_for_walk:
            walks.add(n)
        elif selectively_choose_by_similarity:
          logging.info(f"Selecting neighbors based on similarity for node {node}")
          selected_neighbors_for_walk = get_neighbors_based_on_semantics(node, neighbors)
          for n in selected_neighbors_for_walk:
            walks.add(n)
        else:
          # make every subject and object a node for starting the next walk
          for n in neighbors:
            if isinstance(n[0], URIRef):
              walks.add(n[0])
            if isinstance(n[2], URIRef):
              walks.add(n[2])

    print(f"Node {node} inside has finished")
    node_counter += 1
  
  print(f"All the depth {depth} walks are finished for node {node}")

end_time = datetime.now()
print(f"Time taken to get representative sample: {end_time - start_time}")

# save the representative sample found
start_time = datetime.now()
print(f"Total number of triples found: {len(representative_sample_found)}")
triples_to_turtle(representative_sample_found, "representative_sample_found.ttl")
end_time = datetime.now()
print(f"Time taken to save the representative sample: {end_time - start_time}")

end_time_total = datetime.now()
print(f"\n\nTotal time taken: {end_time_total - start_time_total}")
