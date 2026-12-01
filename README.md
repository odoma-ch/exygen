# Exygen

Exygen is an API-first service for generating and retrieving metadata for SPARQL knowledge graphs, including:

- VoID descriptions
- ShEx schemas
- Knowledge graph samples

The public API documentation (Swagger UI) is available at:
[https://exygen.graphia-ssh.eu/docs](https://exygen.graphia-ssh.eu/docs)

## What changed

This project is now primarily shipped and consumed as an API service (FastAPI + Redis + RQ worker), not as a script-first tool.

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

## Quick start (local development)

### 1) Requirements

- Python `3.12`
- Redis
- Java runtime (OpenJDK 17 is used in Docker images)

Install Python dependencies:

```bash
pip install -r requirements.txt
```

### 2) Configure environment

Create a local `.env` file with:

```env
REDIS_HOST=localhost
REDIS_PORT=6379
REDIS_PASSWORD=
VERBOSE_FLAG=
```

### 3) Start Redis

Run Redis locally (example):

```bash
redis-server
```

### 4) Start the API

```bash
uvicorn api:app --host 0.0.0.0 --port 8000 --reload
```

### 5) Start the worker

In a second terminal:

```bash
python worker.py
```

### 6) Open docs

- Local: `http://localhost:8000/docs`
- Hosted: [https://exygen.graphia-ssh.eu/docs](https://exygen.graphia-ssh.eu/docs)

## Minimal request examples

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

## Full request examples (`curl`)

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

## Docker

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

## Tests

Run tests from the repository root:

```bash
python -m test.test_tutorial
python -m test.test_gesis_scholarly
```

## License

This repository is proprietary and confidential.

See [LICENSE](https://github.com/odoma-ch/exygen/blob/main/LICENSE) for details.
