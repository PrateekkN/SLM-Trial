"""Pydantic models for API request/response schemas."""
from typing import List, Optional
from pydantic import BaseModel, Field


class QueryRequest(BaseModel):
    """Request model for querying documents."""
    question: str = Field(..., description="The question to ask about the documents")
    session_id: Optional[str] = Field(None, description="Session ID for conversation continuity")
    max_results: int = Field(default=5, ge=1, le=5, description="Maximum number of document sources")


class SourceBlock(BaseModel):
    """Source-separated answer block."""
    document_title: str = Field(..., description="Document title")
    section: str = Field("", description="Section header")
    page: Optional[int] = Field(None, description="Page number")
    content: str = Field(..., description="Answer content with inline citations")
    relevance_score: float = Field(..., description="Relevance score")
    chunks_used: List[str] = Field(default_factory=list, description="Chunk IDs used")


class QueryResponse(BaseModel):
    """Response model with source-separated blocks."""
    sources: List[SourceBlock] = Field(default_factory=list, description="Source-separated answer blocks")
    session_id: str = Field(..., description="Session ID")
    query: str = Field(..., description="Original query")
    response_time_ms: int = Field(..., description="Response time in milliseconds")
    no_info_sources: List[str] = Field(default_factory=list, description="Documents with no relevant info")


class Citation(BaseModel):
    """Citation model for source references."""
    source_title: str = Field(..., description="Title of the source document")
    source_uri: str = Field(..., description="URI of the source document")
    excerpt: Optional[str] = Field(None, description="Relevant excerpt from the source")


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



