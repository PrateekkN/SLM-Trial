# PRD: Grounded Knowledge Chatbot (NotebookLM Architecture)

## 1. Overview

RAG-based knowledge assistant mimicking NotebookLM's source-separated, grounded answer architecture. Uses **Retrieve-Then-Read** pipeline with **isolated per-document generation** to achieve functional zero hallucination.

**Core Principle**: The LLM never sees multiple documents simultaneously during answer generation. Each source is processed in isolation, making cross-source contamination impossible.

## 2. Document Corpus

| Category | Content Type |
|----------|-------------|
| Technical Documentation | Hardware, robotics, electronics troubleshooting |
| SOPs | Logistics, warranty, retention, customer support processes |

**Document Profile**: 3-4 pages average, multi-step procedural content.

## 3. NotebookLM-Style Architecture

### 3.1 Retrieve-Then-Read Pipeline (Not Summary API)

**Critical Design Decision**: Do NOT use Vertex AI Search's default summary/answer generation. Instead, use it purely for retrieval.

```
+----------------+     +-------------------+     +-------------------+
|  User Query    | --> | QUERY REWRITER    | --> | Standalone Query  |
| "first point?" |     | (Gemini + History)|     | "Motor E-05..."   |
+----------------+     +-------------------+     +-------------------+
                                                        |
                                                        v
                       +------------------+     +-------------------+
                       | RETRIEVE ONLY    | --> | Raw Chunks        |
                       | (No Summary)     |     | (Top 10-15)       |
                       +------------------+     +-------------------+
                                                        |
                                                        v
                       +------------------+     +-------------------+
                       | STRICT FILTER    | <-- | Score Threshold   |
                       | (Score >= 0.7)   |     | Discard Low       |
                       +------------------+     +-------------------+
                                |
                                v
                       +-------------------+
                       | GROUP BY DOCUMENT |
                       | (Source Isolation)|
                       +-------------------+
                                |
                +---------------+---------------+
                |               |               |
                v               v               v
        +-------------+ +-------------+ +-------------+
        | LLM Call 1  | | LLM Call 2  | | LLM Call 3  |
        | Doc A +     | | Doc B +     | | Doc C +     |
        | History     | | History     | | History     |
        +-------------+ +-------------+ +-------------+
                |               |               |
                v               v               v
        +-------------+ +-------------+ +-------------+
        | Answer A    | | Answer B    | | Answer C    |
        | + Citations | | + Citations | | + Citations |
        +-------------+ +-------------+ +-------------+
                |               |               |
                +---------------+---------------+
                                |
                                v
                       +-------------------+
                       | POST-PROCESS      |
                       | Citation Validate |
                       +-------------------+
                                |
                                v
                       +-------------------+
                       | Source-Separated  |
                       | Response          |
                       +-------------------+
```

### 3.2 Why This Achieves Functional Zero Hallucination

| Technique | How It Prevents Hallucination |
|-----------|------------------------------|
| Query Rewriting | Converts follow-up questions into standalone queries using conversation history. Ensures retrieval finds relevant chunks. |
| Retrieve-Only (No Summary API) | Vertex AI Search returns raw chunks, not synthesized answers. Full control over generation. |
| Source Isolation | LLM generating answer for Doc A literally cannot see Doc B. Cross-contamination impossible. |
| Context Injection | Each isolated LLM call receives conversation history for pronoun resolution (e.g., "it" refers to "robotic arm"). |
| Strict Score Filtering | Chunks below 0.7 relevance discarded. Low-confidence matches never reach LLM. |
| Citation Enforcement | Every sentence requires `[Source ID]`. Sentences without citations are deleted in post-processing. |
| NO_INFO Token | If LLM cannot find answer in provided chunks, it outputs `NO_INFO` instead of guessing. |

## 4. Functional Requirements

### 4.1 Query Processing

| ID | Requirement |
|----|-------------|
| FR-01 | Accept natural language queries |
| FR-02 | Rewrite follow-up queries into standalone queries using conversation history |
| FR-03 | Use Vertex AI Search `multi_turn_expansion_spec` or custom Gemini prompt for query condensation |
| FR-04 | Use Vertex AI Search for retrieval only (disable summary generation) |

### 4.2 Source-Separated Response (NotebookLM Style)

| ID | Requirement |
|----|-------------|
| FR-05 | Display each source as independent block with citation header |
| FR-06 | Never merge information from multiple documents into single answer |
| FR-07 | Show relevance score per source block |

**Response Format**:
```
[Source 1: Motor_Troubleshooting.pdf | Section: Error Codes | Page: 12 | Relevance: 0.94]
The E-05 error indicates motor overheating. Steps: 1) Power off for 10 minutes. 2) Check ventilation slots for blockage.

[Source 2: Warranty_SOP.pdf | Section: Motor Issues | Page: 3 | Relevance: 0.87]
Motor failures within 12 months qualify for free replacement under standard warranty. Requires proof of purchase.

[No other sources contain relevant information for this query]
```

### 4.3 Grounding Constraints (Strict)

| ID | Requirement |
|----|-------------|
| FR-08 | All answers derived exclusively from retrieved chunks |
| FR-09 | LLM must output `NO_INFO` if answer not found in provided chunks |
| FR-10 | Every factual sentence must include inline citation `[chunk_id]` |
| FR-11 | Post-processing removes any sentence without citation |
| FR-12 | Minimum relevance threshold: 0.7 (configurable) |

### 4.4 Conversational Memory

| ID | Requirement |
|----|-------------|
| FR-13 | Maintain session context across interactions in Firestore |
| FR-14 | Store conversation history in Gemini `List[Content]` format |
| FR-15 | Inject last 2-3 exchanges into each isolated LLM call for context awareness |
| FR-16 | Track current troubleshooting step and scenario |
| FR-17 | Use Gemini Context Caching API for frequently accessed documents |

## 5. Data Flow (Step-by-Step)

### Step 0: Query Rewriting (Conversational)
- Retrieve last 2-3 exchanges from Firestore using `session_id`
- Use Gemini or Vertex AI Search `multi_turn_expansion_spec` to rewrite query
- Convert follow-up questions into standalone queries

**Example:**
- User: "How do I fix motor overheating?" → Query: "How do I fix motor overheating?"
- User: "Can you explain the first point?" → Query: "Can you explain powering off motor for 10 minutes to fix overheating?"

### Step 1: Retrieve (Search Only)
- Use Vertex AI Search to retrieve top 10-15 chunks using rewritten query
- **Disable** `summary_spec` in API call
- Return raw chunks with metadata and relevance scores

### Step 2: Filter (Strict Threshold)
- Discard all chunks with relevance score < 0.7
- If zero chunks remain, return "No relevant information found"

### Step 3: Group by Document (Source Isolation)
- Group remaining chunks by `document_id`
- Each group contains only chunks from one source document
- Example: Group A = [chunk_1, chunk_5, chunk_8] all from `Motor_Guide.pdf`

### Step 4: Parallel Generation (Isolated LLM Calls with Context)
- For each document group, make **separate** LLM call
- Each call receives:
  1. Document chunks (grounding)
  2. Last 2-3 conversation exchanges (context awareness)
- Prompt template per call:

```
CONVERSATION HISTORY:
{last_2_3_exchanges}

You are answering based ONLY on the following chunks from "{document_title}".

CHUNKS:
{chunks_from_this_document_only}

USER QUERY: {query}

RULES:
1. Use conversation history ONLY for context (e.g., understanding pronouns like "it")
2. Answer ONLY using information from the chunks above
3. Include [chunk_id] citation after every factual sentence
4. If the answer is not in these chunks, respond with exactly: NO_INFO
5. Do not add any information from your training data or conversation history
```

### Step 5: Post-Process (Citation Validation)
- Parse each generated answer
- Remove any sentence that does not contain `[chunk_id]` citation
- Replace `NO_INFO` responses with "This document does not contain relevant information"

### Step 6: Assemble Response
- Combine all source blocks into final response
- Sort by relevance score (highest first)
- Include metadata header for each block

## 6. Chunking Strategy

| Parameter | Value | Rationale |
|-----------|-------|-----------|
| Chunk Size | 512-768 tokens | Preserves procedural steps; fits LLM context |
| Overlap | 128 tokens | Prevents step fragmentation at boundaries |
| Boundary | Paragraph/Section | Respects document structure |

**Metadata Per Chunk**:
- document_id
- document_title
- section_header
- page_number
- chunk_id (unique)

## 7. Retrieval Configuration

| Parameter | Value | Purpose |
|-----------|-------|---------|
| Initial Retrieval | 10-15 chunks | High recall before filtering |
| Relevance Threshold | 0.7 | Strict filtering; discard low-confidence |
| Max Documents | 5 | Limit parallel LLM calls |
| Embedding Model | text-embedding-004 | Semantic similarity matching |

## 8. Response Schema

```python
{
  "sources": [
    {
      "document_title": "Motor_Troubleshooting.pdf",
      "section": "Error Codes",
      "page": 12,
      "relevance_score": 0.94,
      "content": "The E-05 error indicates... [chunk_12]",
      "chunks_used": ["chunk_12", "chunk_14"]
    },
    {
      "document_title": "Warranty_SOP.pdf",
      "section": "Motor Issues", 
      "page": 3,
      "relevance_score": 0.87,
      "content": "Motor failures within 12 months... [chunk_45]",
      "chunks_used": ["chunk_45"]
    }
  ],
  "no_info_sources": ["General_FAQ.pdf"],
  "session_id": "uuid",
  "query": "original query"
}
```

## 9. Changes to Current Setup

### 9.1 Vertex AI Search Usage

| Current | Required |
|---------|----------|
| Uses `summary_spec` for answer generation | Disable `summary_spec`; retrieve raw chunks only |
| Single merged answer | Multiple isolated LLM calls per document |
| Citations as list | Inline citations per sentence |

### 9.2 Code Changes

| File | Change |
|------|--------|
| `services/vertex_ai.py` | Remove `summary_spec`; return raw chunks with scores; add `multi_turn_expansion_spec` |
| `models/schemas.py` | New `SourceBlock` model; update `QueryResponse`; add `SessionState` model |
| New: `services/query_rewriter.py` | Query condensation using Gemini and conversation history |
| New: `services/generator.py` | Isolated per-document LLM calls with grounding prompt and conversation context |
| New: `services/post_processor.py` | Citation validation; remove uncited sentences |
| New: `services/session_manager.py` | Firestore-based session storage in Gemini `List[Content]` format |
| New: `services/context_cache.py` | Gemini Context Caching API wrapper for document caching |
| `main.py` | Update `/query` to orchestrate rewrite-retrieve-group-generate flow |

### 9.3 Session Persistence

| Current | Required |
|---------|----------|
| In-memory dictionary | Firestore collection `sessions` with Gemini `List[Content]` format |

**Firestore Schema:**
```python
sessions/{session_id}:
  - history: List[Content]  # Gemini message format for direct API reuse
  - focused_doc: Optional[str]  # Currently discussed document
  - current_step: Optional[int]  # Troubleshooting step tracker
  - created_at: Timestamp
  - updated_at: Timestamp
  - cached_docs: List[str]  # Documents with active Gemini context cache
```

### 9.4 Context Caching

**Gemini Context Caching API:**
- Cache frequently accessed documents (3-4 pages) in LLM memory for 24 hours
- Reduces latency by 50-80% and costs by 75% for repeated document queries
- Cache expires automatically; refresh on document updates

**Implementation:**
```python
from vertexai.generative_models import Caching, Part

# Create cache for document
cache = Caching.create(
    model_name="gemini-2.5-pro",
    contents=[Part.from_text(document_text)],
    ttl="24h"
)

# Reuse cached document in subsequent calls
model = GenerativeModel.from_cached_content(cached_content=cache)
```

## 10. Tech Stack

| Layer | Technology | Purpose |
|-------|------------|---------|
| API | FastAPI | REST endpoints |
| Retrieval | Vertex AI Search (retrieve-only mode) | Semantic chunk retrieval |
| Embedding | Vertex AI text-embedding-004 | Query and document vectors |
| Generation | Gemini via Vertex AI | Isolated per-document answer generation |
| Storage | Firestore | Documents, chunks, sessions |
| Hosting | Cloud Run | Scalable stateless deployment |

## 11. Hallucination Prevention Summary

| Layer | Mechanism | Effect |
|-------|-----------|--------|
| Retrieval | Score threshold 0.7 | Low-confidence chunks never reach LLM |
| Grouping | Source isolation | LLM cannot mix documents |
| Generation | Grounding prompt + NO_INFO token | LLM refuses to guess |
| Post-Process | Citation validation | Uncited sentences deleted |
| Response | Source separation | User sees each source independently |

**Expected Hallucination Rate**: <0.1% (functional zero)

## 12. Implementation Priority

1. Implement session persistence in Firestore with Gemini `List[Content]` format
2. Add query rewriting using Gemini or `multi_turn_expansion_spec`
3. Disable `summary_spec` in Vertex AI Search; retrieve raw chunks only
4. Implement source grouping by document_id
5. Create isolated per-document LLM generation with grounding prompt and conversation history
6. Add post-processing citation validation
7. Update response format to source-separated blocks
8. Add relevance threshold filtering
9. Implement Gemini Context Caching for frequently accessed documents

## 13. NotebookLM Alignment Checklist

| NotebookLM Feature | This Architecture | Status |
|--------------------|-------------------|--------|
| Source-separated answers | Isolated per-document generation | Aligned |
| No cross-source mixing | LLM sees one document at a time | Aligned |
| Inline citations | Mandatory `[chunk_id]` per sentence | Aligned |
| Grounded responses only | NO_INFO token + citation validation | Aligned |
| Relevance filtering | 0.7 threshold before LLM | Aligned |
| Conversational context | Session persistence + context injection | Aligned |

## 14. Optional Enhancement: Synthesizer Step

**Gap**: NotebookLM often provides brief summary connecting multiple sources.

**Observation**: Current architecture shows only source-separated blocks. No "executive summary" connecting them.

**Implementation**: Optional final step after all source blocks are generated:

```
Optional: Synthesizer LLM Call (User-Configurable)

Input: All source-separated answers
Prompt: "Generate a 1-2 sentence executive summary connecting these sources"
Output: Brief synthesis shown before source blocks
```

**Trade-off**: Adds latency (~1 second) but improves user experience for complex queries spanning multiple documents.
