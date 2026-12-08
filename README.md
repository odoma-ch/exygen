# Exygen

EXYGEN (EXplore Your Graphs ENgine) helps you understand and query large SPARQL knowledge graphs (KGs). Given a SPARQL endpoint, it automatically generates structured metadata that describes the graph:

- **VoID descriptions**: dataset-level statistics and per-class/predicate partitions.
- **ShEx schemas**: concise, human-readable shapes that describe each class's properties, cardinalities and value types.
- **KG samples**: representative subgraphs that preserve predicate diversity, used to generate metadata for graphs too large to query in full.

This metadata gives LLMs the schema context they need to write SPARQL queries over a KG without fine-tuning. For very large graphs, sampling reduces metadata generation time dramatically (e.g. from 64 minutes to 11 seconds on OpenCitations Meta) and is the only feasible option for schema-rich graphs such as the ORKG. EXYGEN works with several triple stores, including Virtuoso and QLever. For details, see the [paper](https://doi.org/10.83095/ceurws_04312_009).

EXYGEN is delivered as an API service (FastAPI + Redis + RQ worker). The public API documentation (Swagger UI) is available at:
[https://exygen.graphia-ssh.eu/docs](https://exygen.graphia-ssh.eu/docs)

![EXygen architecture and usage diagram](extra/EXYGEN_H.png)

## API overview

Main API endpoints include:

- `POST /generate_void`
- `POST /generate_shex`
- `POST /generate_kg_sample`
- `POST /generate_kg_metadata`
- `POST /status`
- `GET /get_kg_metadata`
- `POST /check_num_triplets`

Most generation endpoints are asynchronous and return a `job_id`. Use `POST /status` to poll job progress.

<details>
<summary><b>Quick start (local development)</b></summary>

#### 1) Requirements

- Python `3.12`
- Redis
- Java runtime (OpenJDK 17 is used in Docker images)

Install Python dependencies:

```bash
pip install -r requirements.txt
```

#### 2) Configure environment

Create a local `.env` file with:

```env
REDIS_HOST=localhost
REDIS_PORT=6379
REDIS_PASSWORD=
VERBOSE_FLAG=
```

#### 3) Start Redis

Run Redis locally (example):

```bash
redis-server
```

#### 4) Start the API

```bash
uvicorn api:app --host 0.0.0.0 --port 8000 --reload
```

#### 5) Start the worker

In a second terminal:

```bash
python worker.py
```

#### 6) Open docs

- Local: `http://localhost:8000/docs`
- Hosted: [https://exygen.graphia-ssh.eu/docs](https://exygen.graphia-ssh.eu/docs)

</details>

<details>
<summary><b>Minimal request examples</b></summary>

Generate VoID:

```json
{
  "kg_name": "Polifonia Organs",
  "kg_endpoint_url": "https://polifonia.disi.unibo.it/organs/sparql",
  "select_topk_graphs": false,
  "topk": 10,
  "pick_graphs_from_tail": false,
  "endpoint_type_checking": true
}
```

Generate ShEx:

```json
{
  "kg_name": "Polifonia Organs",
  "kg_endpoint_url": "https://polifonia.disi.unibo.it/organs/sparql"
}
```

Check job status:

```json
{
  "job_id": "void_polifonia_organs_polifonia.disi.unibo.it/organs/sparql"
}
```

</details>

<details>
<summary><b>Full request examples (curl)</b></summary>

Set a base URL first:

```bash
BASE_URL="http://localhost:8000"
# BASE_URL="https://exygen.graphia-ssh.eu"
```

Generate VoID (`POST /generate_void`)

```bash
curl -X POST "$BASE_URL/generate_void" \
  -H "Content-Type: application/json" \
  -d '{
    "kg_name": "Polifonia Organs",
    "kg_endpoint_url": "https://polifonia.disi.unibo.it/organs/sparql",
    "select_topk_graphs": false,
    "topk": 10,
    "pick_graphs_from_tail": false,
    "endpoint_type_checking": true
  }'
```

Generate ShEx (`POST /generate_shex`)

```bash
curl -X POST "$BASE_URL/generate_shex" \
  -H "Content-Type: application/json" \
  -d '{
    "kg_name": "Polifonia Organs",
    "kg_endpoint_url": "https://polifonia.disi.unibo.it/organs/sparql"
  }'
```

Check job status (`POST /status`)

```bash
curl -X POST "$BASE_URL/status" \
  -H "Content-Type: application/json" \
  -d '{
    "job_id": "void_polifonia_organs_polifonia.disi.unibo.it/organs/sparql"
  }'
```

Retrieve metadata (`GET /get_kg_metadata`)

```bash
curl -G "$BASE_URL/get_kg_metadata" \
  --data-urlencode "kg_name=Polifonia Organs" \
  --data-urlencode "kg_endpoint_url=https://polifonia.disi.unibo.it/organs/sparql"
```

</details>

<details>
<summary><b>Docker</b></summary>

Build images:

```bash
docker build -f Dockerfile_api -t exygen-api .
docker build -f Dockerfile_worker -t exygen-worker .
```

Run API:

```bash
docker run --rm -p 8000:8000 --env-file .env exygen-api
```

Run worker:

```bash
docker run --rm --env-file .env exygen-worker
```

</details>

<details>
<summary><b>Tests</b></summary>

Run tests from the repository root:

```bash
python -m test.test_tutorial
python -m test.test_gesis_scholarly
```

</details>

## Citation

If you use EXYGEN in your work, please cite the following paper:

> Singh, H., Zhu, Y., Colavizza, G., & Romanello, M. (2026). *Enabling Knowledge Graph Understanding at Scale with the EXplore Your Graphs ENgine (EXYGEN)*. In Proceedings of the Third International Workshop on Retrieval-Augmented Generation Enabled by Knowledge Graphs (RAGE-KG 2026). CEUR-WS.org. [https://doi.org/10.83095/ceurws_04312_009](https://doi.org/10.83095/ceurws_04312_009)

```bibtex
@inproceedings{singh2026exygen,
  author    = {Singh, Harshdeep and Zhu, Yurui and Colavizza, Giovanni and Romanello, Matteo},
  title     = {Enabling Knowledge Graph Understanding at Scale with the {EXplore Your Graphs ENgine} ({EXYGEN})},
  booktitle = {Proceedings of the Third International Workshop on Retrieval-Augmented Generation Enabled by Knowledge Graphs (RAGE-KG 2026)},
  series    = {CEUR Workshop Proceedings},
  publisher = {CEUR-WS.org},
  year      = {2026},
  doi       = {10.83095/CEURWS_04312_009},
  url       = {https://ceur-ws.org/Vol-4312/paper20/}
}
```

## License

Released under the [Functional Source License, Version 1.1, MIT Future License](./LICENSE) (FSL-1.1-MIT).

In short: you may use, copy, modify and redistribute the code for any purpose other than a competing commercial use, including internal use, non-commercial education and non-commercial research. Each version converts to the MIT license two years after it is released. Read the [LICENSE](./LICENSE) for the binding terms.

## Credits

Developed by [Harshdeep Singh](https://github.com/Harshdeep1996) at [Odoma](https://github.com/odoma-ch), in the context of the EU-funded [GRAPHIA project](https://graphia-ssh.eu/) (grant ID: [101188018](https://cordis.europa.eu/project/id/101188018)), as part of Task 4.1 (LLM4SSH).
