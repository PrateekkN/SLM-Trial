"""FastAPI application implementing NotebookLM-style RAG architecture."""
import time
import logging
import uuid
from contextlib import asynccontextmanager
from collections import defaultdict
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from config import config
from models.schemas import QueryRequest, QueryResponse, SourceBlock
from services.session_manager import SessionManager
from services.query_rewriter import QueryRewriter
from services.retriever import Retriever
from services.generator import Generator
from services.post_processor import PostProcessor

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

logger = logging.getLogger(__name__)

# Initialize services
session_manager: SessionManager = None
query_rewriter: QueryRewriter = None
retriever: Retriever = None
generator: Generator = None
post_processor: PostProcessor = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown events."""
    global session_manager, query_rewriter, retriever, generator, post_processor
    
    logger.info("Starting application...")
    
    try:
        session_manager = SessionManager()
        query_rewriter = QueryRewriter()
        retriever = Retriever()
        generator = Generator()
        post_processor = PostProcessor()
        
        logger.info("Application started successfully")
        
    except Exception as e:
        logger.error(f"Failed to initialize services: {str(e)}")
        raise
    
    yield
    
    logger.info("Shutting down application...")


# Create FastAPI app
app = FastAPI(
    title="Grounded Knowledge Chatbot",
    description="NotebookLM-style RAG with source-separated answers",
    version="2.0.0",
    lifespan=lifespan
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Request logging middleware
@app.middleware("http")
async def log_requests(request: Request, call_next):
    """Log all HTTP requests with request ID."""
    request_id = str(uuid.uuid4())[:8]
    start_time = time.time()
    
    logger.info(f"[{request_id}] {request.method} {request.url.path}")
    
    try:
        response = await call_next(request)
        process_time = int((time.time() - start_time) * 1000)
        logger.info(f"[{request_id}] {request.method} {request.url.path} - {response.status_code} - {process_time}ms")
        return response
    except Exception as e:
        process_time = int((time.time() - start_time) * 1000)
        logger.error(f"[{request_id}] {request.method} {request.url.path} - ERROR - {process_time}ms - {str(e)}")
        raise


# Global exception handler
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Handle all unhandled exceptions."""
    logger.error(f"Unhandled exception: {str(exc)}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "error": "Internal server error",
            "message": "An unexpected error occurred. Please try again later.",
            "detail": str(exc) if logger.level == logging.DEBUG else None
        }
    )


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "services": {
            "session_manager": session_manager is not None,
            "query_rewriter": query_rewriter is not None,
            "retriever": retriever is not None,
            "generator": generator is not None
        }
    }


@app.post("/query", response_model=QueryResponse)
async def query_documents(request: QueryRequest):
    """Query with NotebookLM-style source-separated answers.
    
    Pipeline:
    1. Rewrite query (for conversational context)
    2. Retrieve chunks from Vertex AI Search (already ranked by semantic similarity)
    3. Group chunks by document
    4. Generate answer per document (isolated to prevent mixing)
    5. Validate citations and return
    """
    if not request.question or not request.question.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty")
    
    start_time = time.time()
    session_id = request.session_id or str(uuid.uuid4())
    
    try:
        # Step 0: Query Rewriting (for conversational context)
        history = session_manager.get_history(session_id, limit=3)
        rewritten_query = query_rewriter.rewrite(request.question, history)
        logger.info(f"Rewritten query: {rewritten_query}")
        
        # Step 1: Retrieve chunks (Vertex AI Search returns ranked by semantic similarity)
        chunks = retriever.retrieve(rewritten_query, max_results=10)
        if not chunks:
            return QueryResponse(
                sources=[],
                session_id=session_id,
                query=request.question,
                response_time_ms=int((time.time() - start_time) * 1000),
                no_info_sources=[]
            )
        
        logger.info(f"Retrieved {len(chunks)} chunks (ranked by Vertex AI semantic similarity)")
        
        # Step 2: Group by document
        # Vertex AI already ranked by relevance, no score filtering needed
        doc_groups = defaultdict(list)
        for chunk in chunks:
            doc_groups[chunk['document_id']].append(chunk)
        
        logger.info(f"Grouped into {len(doc_groups)} documents")
        
        # Step 3: Generate answer per document (isolated generation)
        sources = []
        no_info_sources = []
        
        for doc_id, doc_chunks in list(doc_groups.items())[:request.max_results]:
            doc_title = doc_chunks[0]['document_title']
            doc_section = doc_chunks[0]['section']
            doc_page = doc_chunks[0].get('page')
            
            # Best rank = lowest relevance_rank (1 = most relevant)
            best_rank = min(c.get('relevance_rank', 999) for c in doc_chunks)
            
            # Generate answer for this document only
            answer = generator.generate(
                document_id=doc_id,
                document_title=doc_title,
                chunks=doc_chunks,
                query=request.question,
                history=history
            )
            
            # Step 4: Post-process (citation validation)
            validated_answer = post_processor.validate_citations(answer)
            
            if validated_answer == "NO_INFO":
                no_info_sources.append(doc_title)
            else:
                sources.append(SourceBlock(
                    document_title=doc_title,
                    section=doc_section,
                    page=doc_page,
                    content=validated_answer,
                    relevance_score=round(1.0 / best_rank, 2),  # Convert rank to score (1->1.0, 2->0.5, etc.)
                    chunks_used=[c['chunk_id'] for c in doc_chunks]
                ))
        
        # Sort by relevance (higher score = better)
        sources.sort(key=lambda x: x.relevance_score, reverse=True)
        
        # Store in session history
        if sources:
            session_manager.add_exchange(
                session_id=session_id,
                question=request.question,
                answer=sources[0].content[:500],  # Store first answer excerpt
                sources=[s.dict() for s in sources]
            )
        
        response_time_ms = int((time.time() - start_time) * 1000)
        logger.info(f"Query completed: {len(sources)} sources, {response_time_ms}ms")
        
        return QueryResponse(
            sources=sources,
            session_id=session_id,
            query=request.question,
            response_time_ms=response_time_ms,
            no_info_sources=no_info_sources
        )
        
    except Exception as e:
        logger.error(f"Query failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Query failed: {str(e)}")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)

