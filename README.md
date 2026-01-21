# Grounded Knowledge Chatbot

NotebookLM-style RAG architecture with source-separated answers, grounding, and conversational memory.

## Prerequisites

- Python 3.9+
- Google Cloud Project with billing enabled
- `gcloud` CLI installed and configured
- Google Cloud credentials (service account key or application default credentials)

## Architecture

- **Query Rewriting**: Converts follow-up questions to standalone queries
- **Retrieval**: Vertex AI Search returns raw chunks ranked by semantic similarity (no summary)
- **Grouping**: Chunks grouped by document
- **Isolated Generation**: Separate LLM call per document with conversation history (prevents mixing)
- **Citation Validation**: Removes uncited sentences
- **Session Management**: Firestore-based conversation history

## GCP Setup

### 1. Enable APIs

```bash
gcloud auth application-default login
gcloud config set project YOUR_PROJECT_ID

gcloud services enable discoveryengine.googleapis.com
gcloud services enable firestore.googleapis.com
gcloud services enable aiplatform.googleapis.com
```

### 2. Create Vertex AI Data Store

1. Go to [Vertex AI Search Console](https://console.cloud.google.com/gen-app-builder/data-stores)
2. Create data store with Firestore as source
3. Note the DATA_STORE_ID

### 3. Create Firestore Database

```bash
gcloud firestore databases create --location=us-central1
```

## Local Setup

### 1. Install Dependencies

```bash
# Create virtual environment (recommended)
python -m venv venv

# Activate virtual environment
# On Windows:
venv\Scripts\activate
# On Linux/Mac:
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Configure Environment Variables

```bash
# Copy the example environment file
# Windows:
copy env.example .env
# Linux/Mac:
cp env.example .env

# Edit .env and fill in your values
# Windows: notepad .env
# Linux/Mac: nano .env
```

Required `.env`:

```env
GCP_PROJECT_ID=your-project-id
GCP_LOCATION=global                    # For Vertex AI Search (can be "global")
GEMINI_LOCATION=us-central1            # For Gemini models (must be a region, NOT "global")
VERTEX_DATA_STORE_ID=your-data-store-id
GOOGLE_APPLICATION_CREDENTIALS=path/to/key.json
```

Note: `GCP_LOCATION` is for Vertex AI Search and can be "global". `GEMINI_LOCATION` is for Gemini LLM calls and must be a specific region like `us-central1` (default if not set).

### 3. Run the Server

```bash
# Run with auto-reload (development)
uvicorn main:app --reload --port 8000

# Run in production mode
uvicorn main:app --host 0.0.0.0 --port 8000
```

The API will be available at: `http://localhost:8000`

API documentation (Swagger UI): `http://localhost:8000/docs`

## Testing

```bash
python test_api.py "How do I troubleshoot motor issues?"
```

Response format:
```json
{
  "sources": [
    {
      "document_title": "Motor_Guide.pdf",
      "section": "Troubleshooting",
      "page": 12,
      "content": "Answer with [chunk_0] citations...",
      "relevance_score": 0.94,
      "chunks_used": ["chunk_0", "chunk_2"]
    }
  ],
  "session_id": "uuid",
  "query": "How do I troubleshoot motor issues?",
  "response_time_ms": 2500,
  "no_info_sources": []
}
```

## Key Features

- **Zero Hallucination**: Isolated per-document generation prevents cross-contamination
- **Source Separation**: Each document's answer displayed independently
- **Citation Enforcement**: Every sentence requires inline citation
- **Conversational**: Query rewriting handles follow-up questions
- **Context-Aware**: Conversation history injected into generation

## Project Structure

```
├── main.py                         # FastAPI orchestrator
├── config.py                       # Configuration
├── requirements.txt               
├── services/
│   ├── session_manager.py         # Firestore sessions
│   ├── query_rewriter.py          # Query condensation
│   ├── retriever.py               # Raw chunk retrieval
│   ├── generator.py               # Per-document generation
│   ├── post_processor.py          # Citation validation
│   └── context_cache.py           # Gemini caching
├── models/
│   └── schemas.py                 # Pydantic models
└── PRD_ARCHITECTURE.md            # Architecture document
```

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/health` | Health check |
| POST | `/query` | Query with source-separated responses |
