# Study Synth

Study Synth is a full-stack study app for creating notes, flashcards, and quizzes with AI. Users can also upload source documents and ask the chat or generation panes to use those files as reference material.

## Features

- AI-generated notes, flashcards, quizzes, and chat responses
- Optional retrieval-augmented generation (RAG) using uploaded PDF, TXT, DOCX, and Markdown files
- Persistent, per-user document retrieval with ChromaDB and cached Ollama embeddings
- Provider and model selection, including local Ollama models when available
- Authenticated API and user-owned documents, decks, quizzes, and notes

## Stack

- **Frontend:** React, Vite
- **Backend:** Python 3.11+, Django, Django REST Framework
- **Database:** PostgreSQL
- **Retrieval:** ChromaDB, Ollama embeddings
- **Deployment/dev environment:** Docker Compose

## Run with Docker Compose

### Requirements

- Docker Desktop with Docker Compose
- API key for at least one supported model provider (or local Ollama models)
- Ollama running on the host for document-based RAG (`hf.co/CompendiumLabs/bge-base-en-v1.5-gguf:Q4_K_M`) and optional local generation/evaluation (`qwen3:4b`)

### 1. Create your local API key file

Copy the example file and add your own provider key(s):

~~~powershell
Copy-Item backend/api_key.env.example backend/api_key.env
notepad backend/api_key.env
~~~

The local backend/api_key.env file is ignored by Git. Never commit real keys, paste them into source files, or include them in screenshots. For a hosted deployment, set these values in the hosting provider's encrypted environment-variable or secret settings.

### 2. Start the app

From the repository root:

~~~powershell
docker compose up --build -d
~~~

Open the frontend at [http://localhost:5173](http://localhost:5173). The Django API is available at [http://localhost:8000](http://localhost:8000).

To stop the services while keeping the PostgreSQL data volume:

~~~powershell
docker compose down
~~~

To follow backend logs:

~~~powershell
docker compose logs -f backend
~~~

### Local Ollama models

Install and start [Ollama](https://ollama.com/) on the host, then pull the local models used by Study Synth:

1. **Embedding model** (required for document-based RAG):

~~~powershell
ollama pull hf.co/CompendiumLabs/bge-base-en-v1.5-gguf:Q4_K_M
~~~

2. **Local chat and evaluation judge model** (appears in the generation model selector under `Ollama (local)` and is used as the default Ragas judge):

~~~powershell
ollama pull qwen3:4b
~~~

Verify both models are installed:

~~~powershell
ollama list
~~~

For the reproducible local benchmark set, model tags and approximate sizes are centralized in `backend/decks/ollama_benchmark_models.py`. From `backend/`, pull the configured models one at a time with `ollama pull <tag>`, then run `python -m tests.functionality.check_ollama_models` to record ordinary-generation and JSON-schema results in `backend/results/ollama_compatibility.json`. The models are loaded sequentially; do not run parallel generation across them on a memory-limited machine.

Docker Compose points the backend at Ollama through `host.docker.internal:11434`. AI generation without uploaded source documents does not require the embedding model.

## Local development without Docker

1. Create backend/api_key.env as described above.
2. Start PostgreSQL and configure the database settings expected by backend/config/settings.py.
3. In one terminal, install backend dependencies and run Django:

~~~powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
~~~

4. In another terminal, install and start the frontend:

~~~powershell
cd frontend
npm install
npm run dev
~~~

The Vite app uses http://localhost:8000 for the API by default. Set VITE_API_URL if your backend runs elsewhere.

## Persistent and private data

ChromaDB databases and embedding caches are stored under backend/app/rag/vector_db_cache/ and are ignored by Git. Uploaded user documents are stored under the backend's private media directory and are also ignored. PostgreSQL data is kept in a Docker volume.

## Tests and checks

Run backend tests from backend/:

~~~powershell
python manage.py test
~~~

Build the frontend from frontend/:

~~~powershell
npm run build
~~~

## RAG evaluation

Place evaluation PDFs, TXT, DOCX, or Markdown files in `backend/app/rag/test_documents/`. The 200-case evaluation set is stored at `backend/results/dataset.json`, with varied prompt formulations based on 15 manually labeled source questions. Cases cover direct questions, multi-chunk synthesis, comparisons, specific details, and unanswerable questions. The current corpus does not establish a memory/learning relationship or explain mitosis/meiosis, so those cases check whether the model abstains. Update the dataset's expected answer contents, reference answer, relevant documents, and evidence terms when the fixture documents change.

Run from `backend/` after setting a provider key in `api_key.env` and pulling the Ollama models (`hf.co/CompendiumLabs/bge-base-en-v1.5-gguf:Q4_K_M` and `qwen3:4b`) on the host:

~~~powershell
$env:RAG_EVAL_JUDGE_PROVIDER = "ollama"
$env:RAG_EVAL_JUDGE_MODEL = "qwen3:4b"
python -m tests.evaluation.evaluate
~~~

To rotate generation requests across multiple providers/models, set `RAG_EVAL_MODELS` to a comma-separated list such as `google-groq:openai/gpt-oss-20b,ollama:qwen3:4b`. Each case uses one model for both retrieval variants. The model compatibility probe for all configured website Chat models is `python -m tests.functionality.probe_model_catalog`; its output is saved to `backend/results/model_compatibility.json`.

The existing provider and feature tests are grouped in `backend/tests/functionality/`; the RAG accuracy evaluation and its helper tests are grouped in `backend/tests/evaluation/`.

The evaluation reports:

- **Recall@5:** fraction of labeled evidence terms found in the five retrieved chunks.
- **Precision@5:** fraction of the top five chunks matching a labeled multi-term evidence group.
- **MRR:** reciprocal rank of the first chunk matching a fully labeled relevant-evidence group.
- **Faithfulness (Ragas):** whether generated claims are supported by retrieved context.
- **Context recall (Ragas):** whether retrieved context supports the reference answer.
- **Expected answer content coverage:** fraction of required answer terms/phrases present in each response.

Recall@5 measures evidence-term coverage, while Precision@5 and MRR use manually labeled multi-term relevant-chunk groups. The known-working Groq model generates the answers; local Ollama `qwen3:4b` judges three representative answerable cases by default, using the two highest-ranked chunks to fit its context window and avoid the Groq rate limit. Set `RAG_EVAL_RAGAS_SAMPLE_SIZE` to change that sample. Generation failures are listed per case and excluded from all aggregate scores. Abstention cases are reported separately. Expected answer content coverage is an exact phrase diagnostic, so paraphrases can score lower. Results are diagnostic for this small fixture set, not a general accuracy guarantee. Results are written under `backend/results/`: `results.json`, a single combined `result.png` showing the mean for each metric. Set `RAG_EVAL_PROVIDER` and `RAG_EVAL_MODEL` to choose the generation model; use `RAG_EVAL_JUDGE_PROVIDER` and `RAG_EVAL_JUDGE_MODEL` to change the Ragas judge. Keep provider keys in ignored `api_key.env` or the host's secret manager.

Run the small evaluation helper tests from `backend/`:

~~~powershell
python -m unittest tests.evaluation.test_rag_evaluation
~~~
