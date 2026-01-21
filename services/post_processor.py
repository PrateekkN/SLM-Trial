"""Post-processing for citation validation."""
import logging
import re

logger = logging.getLogger(__name__)


class PostProcessor:
    """Validate and clean generated answers."""
    
    @staticmethod
    def validate_citations(answer: str) -> str:
        """Remove sentences without citations.
        
        Args:
            answer: Generated answer
        
        Returns:
            Cleaned answer with only cited sentences
        """
        if answer == "NO_INFO":
            return "NO_INFO"
        
        try:
            # Split into sentences
            sentences = re.split(r'(?<=[.!?])\s+', answer)
            
            # Keep only sentences with citations [chunk_X]
            validated = []
            for sentence in sentences:
                if '[chunk_' in sentence:
                    validated.append(sentence)
                else:
                    logger.debug(f"Removed uncited sentence: {sentence[:50]}")
            
            result = ' '.join(validated)
            logger.info(f"Citation validation: {len(sentences)} → {len(validated)} sentences")
            
            return result if result else "NO_INFO"
            
        except Exception as e:
            logger.error(f"Citation validation failed: {e}")
            return answer
    
    @staticmethod
    def format_no_info(document_title: str) -> str:
        """Format NO_INFO response."""
        return f"This document does not contain relevant information for your query."
