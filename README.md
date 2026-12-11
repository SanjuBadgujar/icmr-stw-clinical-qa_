# ICMR STW Clinical Q&A

A demo application for searching Indian Council of Medical Research (ICMR) Standard Treatment Workflow (STW) PDFs. It combines semantic document search with a knowledge graph, then asks a Groq-hosted language model to answer from the retrieved evidence.

> **Clinical safety:** This is an educational software prototype, not medical advice or a clinically validated decision-support system. Always verify information in the cited ICMR document and consult a qualified clinician.

## Features

- **Ask questions in a Streamlit UI** and receive an answer grounded in retrieved ICMR passages, with source filename, page, and evidence.
- **Hybrid retrieval:** semantic vector search plus optional knowledge-graph facts associated with retrieved conditions.
- **Knowledge graph view:** inspect condition relationships, evidence, source pages, and a question-focused graph diagram.
- **Single and bulk PDF ingestion in the UI:** upload guideline PDFs, parse and chunk them, create embeddings, update the vector store, extract graph facts, and rebuild the graph.
- **PDF upload API:** perform the same ingestion from `POST /upload`.
- **Retrieval controls:** choose the number of source passages and whether to include graph retrieval.
- **Source and graph pagination** for reviewing long result lists.
- **Retrieval evaluation panel:** compare vector-only and hybrid retrieval on a small curated question set using keyword coverage, complete matches, and retrieval time.
- **Optional Redis cache** for repeated retrieval requests. Redis is an optimization; the vector database and graph remain the source of retrieved data.
- **Readable provider errors:** Groq errors include a code and HTTP status. For example, HTTP 429 explains that the key hit its limit and suggests waiting for reset or configuring another key with available quota.
- **CLI and Python pipeline facade** for downloading, parsing, indexing, graph extraction, evaluation, and maintenance.
- **Selectable storage backends:** local Qdrant or NumPy vectors, optional Supabase Postgres with pgvector, local JSON graph, or optional Neo4j.

## LLM and embedding models

### Answer generation and graph extraction

The app calls the **Groq API** using the Groq Python SDK. The default model ID is `openai/gpt-oss-120b`, configured in `icmr_qa/config.py` and overridable with `GROQ_MODEL`.

The model is used for two tasks:

1. Generate an answer from the retrieved ICMR passages and graph facts.
2. Extract candidate knowledge-graph triples from parsed chunks.

Prompts instruct answer generation to use the supplied context, avoid adding unsupported medical facts, and cite available sources. Extracted triples are checked against the source chunk; triples without evidence that appears in the chunk are discarded. These checks help keep results traceable, but do not prove clinical correctness. The Groq model ID can be changed to another model enabled for your Groq account.

### Semantic search embeddings

The default embedding model is `BAAI/bge-small-en-v1.5`, run locally through FastEmbed (384 dimensions). Groq is not used to create embeddings. Keeping embeddings local means vectorization does not consume Groq API requests.

## Architecture

```mermaid
flowchart LR
    PDF[ICMR guideline PDFs] --> PARSE[PDF parser and chunker]
    PARSE --> CHUNKS[Structured chunks with page and source]
    CHUNKS --> EMBED[FastEmbed: bge-small-en-v1.5]
    EMBED --> VDB[(Qdrant / NumPy / pgvector)]
    CHUNKS --> EXTRACT[Groq: grounded triple extraction]
    EXTRACT --> VALIDATE[Evidence and schema validation]
    VALIDATE --> GRAPH[(Local graph JSON / Neo4j)]

    QUESTION[User question] --> CACHE{Optional Redis cache}
    CACHE -->|miss| QEMBED[Local query embedding]
    QEMBED --> VDB
    VDB --> HITS[Relevant passages]
    HITS --> SEEDS[Condition seeds]
    SEEDS --> GRAPH
    GRAPH --> FACTS[Related graph facts]
    HITS --> CONTEXT[Retrieved context]
    FACTS --> CONTEXT
    CONTEXT --> GROQ[Groq answer generation]
    GROQ --> RESULT[Answer, sources, graph view]
```

### Request flow

1. The user asks a question in Streamlit or sends it to `POST /ask`.
2. The question is embedded locally and searched in the configured vector backend.
3. If graph retrieval is enabled, condition names from the best passages seed a graph lookup.
4. Retrieved passages and graph facts are provided to the configured Groq model.
5. The UI displays the answer, source passages, similarity information, and graph facts. Similarity is a retrieval relevance score, **not** a probability or answer-accuracy score.

### Document ingestion flow

PDFs are saved under `data/pdfs/`. The parser extracts text page by page, splits it by workflow and section headings, then makes overlapping chunks. Image-only pages can use the optional OCR extra. Chunks retain metadata such as condition, specialty, ICD code, section, source filename, and page. The pipeline embeds chunks, rebuilds the vector index, extracts evidence-grounded graph triples with Groq, and refreshes the selected graph backend. Identical uploads are skipped; existing PDFs are retained.

## Project structure

```text
.
├── streamlit_app.py          # Streamlit application entry point
├── main.py                   # FastAPI routes: /health, /ask, /upload
├── manage.py                 # Single CLI entry point for pipeline operations
├── pyproject.toml            # Package metadata and dependencies
├── .env.example              # Environment variable template
├── icmr_qa/
│   ├── config.py             # Environment and backend configuration
│   ├── pipeline.py           # Reusable ICMRPipeline class
│   ├── ingestion.py          # Shared upload and rebuild workflow
│   ├── rag.py                # Context-grounded answer generation
│   ├── retrieve.py           # Hybrid retrieval and optional Redis cache
│   ├── embed.py              # Local text embeddings
│   ├── vector_store.py       # Qdrant, NumPy, and pgvector adapters
│   ├── graph_store.py        # Local graph and Neo4j adapters
│   ├── parse_pdfs.py         # PDF extraction, chunking, optional OCR
│   ├── extract_kg.py         # Groq graph extraction and validation
│   ├── errors.py             # Structured, user-facing provider errors
│   └── ui/                   # Streamlit layout, results, graph, and evaluation
├── tests/                    # Offline smoke tests
└── data/                     # Local PDFs and generated indexes (not committed)
```

The `ICMRPipeline` class provides reusable methods for Python callers. Importing pipeline modules does not start processing. The CLI dispatches operations through this shared facade.

## Setup and run locally

### 1. Requirements

- Python 3.10 or newer
- A Groq API key for answer generation and graph extraction
- Internet access the first time FastEmbed downloads its embedding model
- Optional: Redis, Supabase/pgvector, or Neo4j, depending on your selected backends

### 2. Create a virtual environment and install

From the project root in PowerShell:

```powershell
py -3.10 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e .
```

For OCR support on image-based PDFs and development dependencies:

```powershell
pip install -e ".[ocr,dev]"
```

If PowerShell blocks virtual environment activation, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` and activate again.

### 3. Configure the environment

```powershell
Copy-Item .env.example .env
```

Open `.env` and set `GROQ_API_KEY`. The example file contains cloud backend placeholders. To start with local storage and no cloud database accounts, set:

```dotenv
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=openai/gpt-oss-120b
VECTOR_BACKEND=qdrant
GRAPH_BACKEND=local
REDIS_URL=
```

Leave the cloud-only values such as `SUPABASE_DB_URL` and Neo4j credentials blank when using local backends. Do not commit `.env` or publish API keys. Restart the app after changing environment values.

Backend options:

| Setting | Options | Default | Notes |
|---|---|---|---|
| `VECTOR_BACKEND` | `qdrant`, `numpy`, `pgvector` | `qdrant` | Qdrant stores locally under `data/qdrant`; NumPy is a simple local fallback; pgvector uses Postgres. |
| `GRAPH_BACKEND` | `local`, `neo4j` | `local` | Local graph is stored as `data/graph.json`; Neo4j requires connection settings. |
| `REDIS_URL` | Redis URL or blank | blank | Optional retrieval cache. Use `rediss://` where TLS is required. |

For `pgvector`, set `VECTOR_BACKEND=pgvector` and configure `SUPABASE_DB_URL` with a PostgreSQL connection URL. For Neo4j, set `GRAPH_BACKEND=neo4j` and configure `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASS`, and, if needed, `NEO4J_DATABASE`.

### 4. Add guideline PDFs and build the index

You can either use the UI upload after starting the app, or download the configured ICMR PDFs and build the index from the CLI:

```powershell
python manage.py download
python manage.py inspect-pdfs
python manage.py parse-pdfs
python manage.py index-vectors
python manage.py extract-kg --limit 20
python manage.py extract-kg
python manage.py graph-build
python manage.py check
```

`extract-kg --limit 20` is an optional small pilot before extracting all chunks. Extraction is resumable; rerunning it continues with chunks that are not marked complete. If you use Neo4j, use `python manage.py graph-load --wipe` instead of `graph-build` to load the graph into Neo4j.

Alternatively, start the UI and upload one or several PDFs through **Add guideline PDFs**. The upload workflow runs parsing, indexing, and graph updates for you. Limits default to 20 PDFs, 50 MB per file, and 100 MB per upload batch; override with `UPLOAD_MAX_FILES`, `UPLOAD_MAX_FILE_MB`, and `UPLOAD_MAX_BATCH_MB`.

### 5. Run the Streamlit app

```powershell
streamlit run streamlit_app.py
```

Open the local URL printed by Streamlit (usually `http://localhost:8501`). Use the upload panel to add PDFs, then ask a question. For repeat questions, set `REDIS_URL` to enable the optional cache.

### Run the REST API (optional)

In another activated terminal:

```powershell
uvicorn main:app --host 127.0.0.1 --port 8000 --workers 1
```

- `GET /health` — liveness response.
- `POST /ask` — JSON question request.
- `POST /upload` — multipart upload of one or more PDFs.
- `GET /docs` — interactive OpenAPI documentation.

Example question request:

```powershell
Invoke-RestMethod -Method Post -Uri http://localhost:8000/ask `
  -ContentType 'application/json' `
  -Body '{"question":"How is acute kidney injury managed?","top_k":5,"use_graph":true}'
```

Example multipart upload with curl:

```bash
curl -X POST http://localhost:8000/upload \
  -F "files=@guideline-a.pdf" \
  -F "files=@guideline-b.pdf"
```

If `APP_PASSCODE` is set, include the `X-App-Passcode` header with the upload request. The API returns structured provider errors with a status code; HTTP 429 indicates the Groq key hit a request or usage limit.

## Push this project to GitHub

1. Sign in to GitHub and create a **new empty repository**. Choose a name such as `icmr-stw-clinical-qa`. Do not initialize it with a README, `.gitignore`, or license because those files already exist in this folder.
2. In PowerShell, go to this project folder and initialize Git if it is not already initialized:

   ```powershell
   cd D:\icmr-kg-qa
   git init -b main
   git add .
   git status --short
   git diff --cached --name-only
   ```

3. Check the staged file list before continuing. It should **not** include `.env`, `.venv/`, `.streamlit/secrets.toml`, private PDFs, or generated data. These are excluded by `.gitignore`. If you see a secret file in the staged list, stop and unstage it before committing.
4. Commit the project and connect the empty GitHub repository. Replace `YOUR-USERNAME` and `YOUR-REPOSITORY` with the values shown on GitHub:

   ```powershell
   git commit -m "Prepare ICMR STW Q&A app"
   git remote add origin https://github.com/YOUR-USERNAME/YOUR-REPOSITORY.git
   git push -u origin main
   ```

   GitHub may open a browser sign-in flow the first time you push. For later code changes, use `git add .`, `git commit -m "Describe the change"`, then `git push`.

## Deploy the Streamlit app

### Prepare cloud services

For a quick local-only demo, Qdrant and the local graph can run without accounts, but files stored on a hosted app's local disk may disappear when the app restarts. For a more persistent demo, configure cloud backends:

1. Create a Groq API key and select a model available to that account. The app defaults to `openai/gpt-oss-120b`.
2. Create a Postgres database with pgvector (for example, Supabase) and copy its PostgreSQL connection string. Set `VECTOR_BACKEND` to `pgvector`.
3. Create a Neo4j Aura database and note its URI, username, and password. Set `GRAPH_BACKEND` to `neo4j`.
4. Optionally provision Redis and set `REDIS_URL` to enable retrieval caching.

The deployed app can receive secrets through Streamlit's Secrets settings. `icmr_qa/config.py` reads those secrets as well as local `.env` values. Keep all credentials out of GitHub.

### Create the Streamlit deployment

1. Open [Streamlit Community Cloud](https://share.streamlit.io/) and sign in with GitHub. Authorize access to the repository you just created.
2. Choose **Create app**, then select the GitHub repository, the `main` branch, and `streamlit_app.py` as the app file.
3. Open **Advanced settings** and paste secrets in TOML format. Example (replace every placeholder with your own credentials):

   ```toml
   GROQ_API_KEY = "your-groq-api-key"
   GROQ_MODEL = "openai/gpt-oss-120b"
   APP_PASSCODE = "choose-a-long-shared-passcode"

   VECTOR_BACKEND = "pgvector"
   SUPABASE_DB_URL = "postgresql://..."

   GRAPH_BACKEND = "neo4j"
   NEO4J_URI = "neo4j+s://..."
   NEO4J_USER = "neo4j"
   NEO4J_PASS = "your-neo4j-password"
   NEO4J_DATABASE = "neo4j"

   # Optional
   REDIS_URL = "rediss://..."
   RETRIEVAL_CACHE_TTL = 300
   RETRIEVAL_CACHE_VERSION = "v1"
   ```

4. Select a supported Python version, save the settings, and deploy. Open the app URL shown by Community Cloud.
5. Upload PDFs through the app's **Add guideline PDFs** panel. The first indexing run can take a while because it downloads the embedding model and processes the selected documents.
6. Review the deployment logs in Community Cloud if startup or database connection fails. After code changes, push to GitHub; Community Cloud watches the repository and redeploys updates.

**Storage note:** Community Cloud's app filesystem is not durable storage. The configured pgvector and Neo4j services can retain their indexes, but PDFs and intermediate chunk files saved on the app's local disk are not a durable document archive. Keep a source copy of uploaded PDFs outside the app. If you need reliable re-indexing after restarts, add persistent object storage for PDFs and adapt ingestion to read from it. The FastAPI service is separate from this Streamlit deployment; deploy `main.py` to a separate Python web service if you need the REST API online.

**Access note:** Set `APP_PASSCODE` before sharing a public app to require the shared passcode in the UI. Treat this as a basic demo gate, not per-user authentication or authorization.

## CLI reference

Run `python manage.py --help` for the current command list. Common commands:

```text
download          Download configured ICMR STW PDFs
inspect-pdfs      Check PDF text and workflow headers
parse-pdfs        Create structured text chunks
index-vectors     Embed chunks and rebuild the vector store
extract-kg        Extract evidence-grounded graph triples with Groq
graph-build       Build the local graph JSON
graph-load        Load graph triples into Neo4j
check             Check configured service connections
evaluate          Run the curated retrieval benchmark
graph-export      Export an interactive local graph HTML file
keepalive         Ping configured cloud databases
sqlite-import     Convert a legacy SQLite chunks table to JSONL
```

The pipeline is also importable from Python:

```python
from icmr_qa.pipeline import ICMRPipeline

pipeline = ICMRPipeline()
chunks = pipeline.parse_pdfs()
points = pipeline.index_vectors()
```

## Retrieval evaluation and correctness

The UI and `python manage.py evaluate` compare vector-only retrieval with vector-plus-graph retrieval on a small hand-curated set of questions. The report includes expected-keyword coverage, complete keyword matches, and mean retrieval time. `python manage.py evaluate --answers` additionally calls Groq and checks for expected terms in generated responses.

These measurements are **project diagnostics**, not an accuracy percentage, confidence score, clinical validation, or proof that an answer is correct. For each response, inspect the cited passages and verify them against the original guideline.

## Redis cache behavior

Redis caches retrieved passage and graph-result sets for repeated normalized questions and matching retrieval settings. It does not replace Qdrant, Postgres, or Neo4j, and it does not cache Groq answer text. Configure `REDIS_URL` to a Redis Cloud or Upstash URL; `RETRIEVAL_CACHE_TTL` sets the cache lifetime in seconds (default `300`). `RETRIEVAL_CACHE_VERSION` can be incremented to invalidate older keys. If Redis is unset or unavailable, retrieval continues without caching. Rebuilding indexes clears cached retrieval entries when Redis is connected.

## Troubleshooting

| Message or symptom | What to check |
|---|---|
| Groq HTTP 429 / rate limit | Wait for the limit reset, reduce request volume, or configure another Groq API key with available quota. |
| Groq HTTP 401 | Check that `GROQ_API_KEY` is valid and set in `.env` (or deployment secrets), then restart the app. |
| Groq HTTP 403 | Check account/model access and the `GROQ_MODEL` setting. |
| No PDFs or chunks | Upload PDFs in the UI, or put PDF files in `data/pdfs/` and run `python manage.py inspect-pdfs`. |
| Image-only PDF pages are skipped | Install OCR support with `pip install -e ".[ocr]"` and reparse the PDFs. |
| No graph facts | Run `python manage.py extract-kg`, then `python manage.py graph-build` for local graph or `python manage.py graph-load --wipe` for Neo4j. |
| Neo4j connection failure | Verify URI, username, password, database name, and that the Aura instance is active. |
| pgvector connection failure | Verify `VECTOR_BACKEND=pgvector`, `SUPABASE_DB_URL`, and pgvector availability in the database. |
| Repeated questions are not cached | Configure a reachable `REDIS_URL`; cache failures are intentionally ignored so retrieval can continue. |

## Data and source documents

ICMR STW PDFs are not bundled with this repository. Download them from the [ICMR Standard Treatment Workflows page](https://www.icmr.gov.in/standard-treatment-workflows-stws) or upload PDFs you are authorized to use. Local PDFs and generated index files are stored under `data/` and are excluded from version control by default.
