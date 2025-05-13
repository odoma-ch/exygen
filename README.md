# ques-to-kg
Question to KG exploration task

# Project Name

## Requirements

- Python version: 3.12.9
- Install dependencies:
  ```bash
  pip install -r requirements.txt
  ```
  If using uv:
  ```bash
  uv pip install -r requirements.txt
  ```

## Running the API

Start the API server with:

```bash
uvicorn main:app --host 0.0.0.0 --port 8000
```

## Running the API (Docker)

```bash
docker build -t vs-generator .
docker run --memory=12g --memory-swap=12g -p 8000:8000 --env-file .env -v $(pwd)/data:/app/data vs-generator
```

## Running Tests

Run the following commands from the base of the repository (where you can find the `src` and `test` folders):

```bash
python -m test.test_tutorial
python -m test.test_gesis_scholarly
```

## Tools

### Generate VOID

Two examples are provided in the main part of the function:
- One with an RDF
- Another with the SPARQL endpoint

### ShEx Converter

To run the ShEx converter, provide a path to the VOID file.
(Note: This will be updated in the future to accept VOID text directly)