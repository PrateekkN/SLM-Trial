"""Query rewriting for conversational flow."""
import logging
from typing import List, Dict
import vertexai
from vertexai.generative_models import GenerativeModel
from config import config

logger = logging.getLogger(__name__)


class QueryRewriter:
    """Rewrite follow-up queries into standalone queries."""
    
    def __init__(self):
        """Initialize Gemini model for query rewriting."""
        # Use gemini_location (region like us-central1), NOT global
        vertexai.init(project=config.project_id, location=config.gemini_location)
        self.model = GenerativeModel("gemini-2.5-pro")
        logger.info(f"Initialized QueryRewriter with Gemini at {config.gemini_location}")
    
    def rewrite(self, query: str, history: List[Dict]) -> str:
        """Rewrite query using conversation history.
        
        Args:
            query: User query (may be follow-up question)
            history: Conversation history (last 2-3 exchanges)
        
        Returns:
            Standalone query for retrieval
        """
        # If no history, return original query
        if not history:
            return query
        
        try:
            # Build context from history
            context = "\n".join([
                f"Q: {h['question']}\nA: {h['answer'][:200]}"
                for h in history[-2:]  # Last 2 exchanges
            ])
            
            prompt = f"""Given the conversation history and a follow-up question, rewrite the follow-up question into a standalone question that can be used for document search.

CONVERSATION HISTORY:
{context}

FOLLOW-UP QUESTION:
{query}

INSTRUCTIONS:
- If the follow-up question is already standalone, return it as-is
- If it contains pronouns (it, that, this, etc.), replace with specific entities from history
- If it refers to "first point", "step 1", etc., include the actual content from history
- Keep the rewritten question concise and searchable
- Output ONLY the rewritten question, nothing else

REWRITTEN QUESTION:"""
            
            response = self.model.generate_content(prompt)
            rewritten = response.text.strip()
            
            logger.info(f"Query rewriting: '{query}' → '{rewritten}'")
            return rewritten
            
        except Exception as e:
            logger.error(f"Query rewriting failed: {e}")
            # Fallback: return original query
            return query
