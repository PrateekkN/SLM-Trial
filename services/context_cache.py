"""Gemini context caching for frequently accessed documents."""
import logging
from typing import Optional, Dict
import vertexai
from vertexai.preview import caching
from datetime import datetime, timedelta
from config import config

logger = logging.getLogger(__name__)


class ContextCache:
    """Manage Gemini context caching for documents."""
    
    def __init__(self):
        """Initialize context cache manager."""
        # Use gemini_location (region like us-central1), NOT global
        vertexai.init(project=config.project_id, location=config.gemini_location)
        self.caches: Dict[str, caching.CachedContent] = {}
        logger.info(f"Initialized ContextCache at {config.gemini_location}")
    
    def get_or_create_cache(self, document_id: str, content: str) -> Optional[str]:
        """Get or create cache for document.
        
        Args:
            document_id: Document ID
            content: Document content
        
        Returns:
            Cache name or None if caching fails
        """
        try:
            # Check if cache exists
            if document_id in self.caches:
                logger.info(f"Using existing cache for {document_id}")
                return self.caches[document_id].name
            
            # Create new cache (24 hour TTL)
            cache = caching.CachedContent.create(
                model_name="gemini-2.5-pro",
                system_instruction="You are a technical support assistant. Answer based only on provided documents.",
                contents=[content],
                ttl=timedelta(hours=24)
            )
            
            self.caches[document_id] = cache
            logger.info(f"Created cache for {document_id}")
            return cache.name
            
        except Exception as e:
            logger.error(f"Context caching failed for {document_id}: {e}")
            return None
    
    def clear_cache(self, document_id: str):
        """Clear cache for document."""
        try:
            if document_id in self.caches:
                self.caches[document_id].delete()
                del self.caches[document_id]
                logger.info(f"Cleared cache for {document_id}")
        except Exception as e:
            logger.error(f"Failed to clear cache: {e}")
