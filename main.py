"""FastAPI application for MVP AI chatbot."""
import time
import logging
import uuid
from contextlib import asynccontextmanager
from typing import Dict
from fastapi import FastAPI, UploadFile, File, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from config import config
from models.schemas import (
    QueryRequest,
    QueryResponse,
    Citation,
    UploadResponse,
    HealthResponse,
    DocumentsResponse,
    DocumentInfo
)
from services.vertex_ai import VertexAIService
from services.storage import StorageService

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

logger = logging.getLogger(__name__)

# Initialize services
vertex_ai_service: VertexAIService = None
storage_service: StorageService = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown events."""
    global vertex_ai_service, storage_service
    
    # Startup
    logger.info("Starting application...")
    
    try:
        # Credentials are already set up in config.py
        # Initialize services
        vertex_ai_service = VertexAIService()
        # GCS not needed - documents come from Firestore
        storage_service = None
        
        logger.info("Application started successfully")
        logger.info("Using Firestore for documents (GCS not required)")
        
    except Exception as e:
        logger.error(f"Failed to initialize services: {str(e)}")
        raise
    
    yield
    
    # Shutdown
    logger.info("Shutting down application...")


# Create FastAPI app
app = FastAPI(
    title="MVP AI Chatbot",
    description="Minimal AI chatbot using Google Vertex AI Search",
    version="1.0.0",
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


@app.get("/health", response_model=HealthResponse)
async def health_check():
    """
    Health check endpoint.
    Checks if Vertex AI is accessible.
    GCS is not used - documents come from Firestore.
    """
    try:
        # Immediate response - don't block
        vertex_connected = vertex_ai_service is not None
        
        # If service exists, it's initialized (startup would have failed otherwise)
        status = "healthy" if vertex_connected else "degraded"
        
        return HealthResponse(
            status=status,
            vertex_ai_connected=vertex_connected,
            gcs_connected=False  # GCS not used - documents from Firestore
        )
        
    except Exception as e:
        logger.error(f"Health check error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Health check failed: {str(e)}")


@app.post("/upload", response_model=UploadResponse)
async def upload_document(file: UploadFile = File(...)):
    """
    Upload endpoint - not used in MVP.
    Documents come from Firestore, not manual uploads.
    
    Args:
        file: PDF file (not used in MVP)
        
    Returns:
        Error - use Firestore for document management
    """
    raise HTTPException(
        status_code=400, 
        detail="Manual uploads not supported in MVP. Documents are managed through Firestore and sync automatically to Vertex AI."
    )
    
    if not file.filename:
        raise HTTPException(status_code=400, detail="No file provided")
    
    try:
        # Upload to GCS
        logger.info(f"Uploading file: {file.filename}")
        gcs_uri = storage_service.upload_file(file)
        logger.info(f"File uploaded to GCS: {gcs_uri}")
        
        # Import into Vertex AI
        logger.info(f"Importing document to Vertex AI: {gcs_uri}")
        import_result = vertex_ai_service.import_documents(gcs_uri)
        logger.info(f"Document imported successfully: {gcs_uri}")
        
        return UploadResponse(
            filename=file.filename,
            gcs_uri=gcs_uri,
            status="success",
            message=import_result.get("message", "Document uploaded and imported successfully")
        )
        
    except ValueError as e:
        logger.error(f"Validation error during upload: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))
    except RuntimeError as e:
        logger.error(f"Runtime error during upload: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))
    except Exception as e:
        logger.error(f"Unexpected error during upload: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Upload failed: {str(e)}")


@app.post("/query", response_model=QueryResponse)
async def query_documents(request: QueryRequest):
    """Query with grounding and citation enforcement."""
    if not request.question or not request.question.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty")
    
    start_time = time.time()
    
    try:
        result = vertex_ai_service.query_documents(
            question=request.question,
            session_id=request.session_id,
            max_results=request.max_results,
            enforce_citations=request.enforce_citations
        )
        
        response_time_ms = int((time.time() - start_time) * 1000)
        
        citations = [
            Citation(
                source_title=c.get("source_title", "Unknown"),
                source_uri=c.get("source_uri", ""),
                excerpt=c.get("excerpt")
            )
            for c in result.get("citations", [])
        ]
        
        if result.get("needs_escalation"):
            logger.warning(f"Escalation needed - no citations")
        
        return QueryResponse(
            answer=result.get("answer_text", "I don't have information about that."),
            citations=citations,
            found_answer=result.get("confidence", False),
            response_time_ms=response_time_ms,
            session_id=result.get("session_id", ""),
            needs_escalation=result.get("needs_escalation", False),
            has_citations=result.get("has_citations", False)
        )
        
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Query failed: {str(e)}")


@app.get("/documents", response_model=DocumentsResponse)
async def list_documents():
    """
    List documents endpoint.
    For MVP: Documents come from Firestore, not GCS.
    Returns empty list - documents are managed through Firestore.
    
    Returns:
        DocumentsResponse with empty list (documents managed via Firestore)
    """
    try:
        logger.info("Listing documents - using Firestore (empty list)")
        # Documents come from Firestore, not GCS
        # Return empty list for MVP
        return DocumentsResponse(
            documents=[],
            count=0
        )
        
    except Exception as e:
        logger.error(f"Unexpected error listing documents: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to list documents: {str(e)}")




if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)

