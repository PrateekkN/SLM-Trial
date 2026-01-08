"""Pydantic models for API request/response schemas."""
from typing import List, Optional
from pydantic import BaseModel, Field


class QueryRequest(BaseModel):
    """Request model for querying documents with conversational support."""
    question: str = Field(..., description="The question to ask about the documents")
    session_id: Optional[str] = Field(None, description="Session ID for conversation continuity")
    max_results: int = Field(default=5, ge=1, le=20, description="Maximum number of results to return")
    enforce_citations: bool = Field(default=True, description="Enforce citation requirement (no hallucination)")


class Citation(BaseModel):
    """Citation model for source references."""
    source_title: str = Field(..., description="Title of the source document")
    source_uri: str = Field(..., description="URI of the source document")
    excerpt: Optional[str] = Field(None, description="Relevant excerpt from the source")


class QueryResponse(BaseModel):
    """Response model for query results with grounding and escalation support."""
    answer: str = Field(..., description="The AI-generated answer")
    citations: List[Citation] = Field(default_factory=list, description="List of citations from knowledge base")
    found_answer: bool = Field(..., description="Whether an answer was found in the documents")
    response_time_ms: int = Field(..., description="Response time in milliseconds")
    session_id: str = Field(..., description="Session ID for conversation continuity")
    needs_escalation: bool = Field(default=False, description="Whether to escalate to human specialist")
    has_citations: bool = Field(..., description="Whether response includes citations (grounding validation)")


class UploadResponse(BaseModel):
    """Response model for file upload."""
    filename: str = Field(..., description="Name of the uploaded file")
    gcs_uri: str = Field(..., description="Google Cloud Storage URI")
    status: str = Field(..., description="Upload status (success, error)")
    message: str = Field(..., description="Status message")


class HealthResponse(BaseModel):
    """Response model for health check."""
    status: str = Field(..., description="Overall health status")
    vertex_ai_connected: bool = Field(..., description="Whether Vertex AI is accessible")
    gcs_connected: bool = Field(..., description="Whether GCS is accessible")


class DocumentInfo(BaseModel):
    """Model for document information."""
    filename: str = Field(..., description="Name of the document")
    gcs_uri: str = Field(..., description="Google Cloud Storage URI")
    size: Optional[int] = Field(None, description="File size in bytes")


class DocumentsResponse(BaseModel):
    """Response model for listing documents."""
    documents: List[DocumentInfo] = Field(default_factory=list, description="List of uploaded documents")
    count: int = Field(..., description="Total number of documents")



