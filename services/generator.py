"""Per-document answer generation."""
import logging
from typing import List, Dict
import vertexai
from vertexai.generative_models import GenerativeModel
from config import config

logger = logging.getLogger(__name__)


class Generator:
    """Generate answers per document with grounding."""
    
    GROUNDING_PROMPT = """CONVERSATION HISTORY (for context only):
{history}

You are answering based ONLY on the following chunks from "{document_title}".

CHUNKS:
{chunks}

USER QUERY: {query}

RULES:
1. Use conversation history ONLY for context (e.g., understanding pronouns like "it")
2. Answer ONLY using information from the chunks above
3. Include the exact citation from chunk header (e.g., [chunk_0], [chunk_13]) after every factual sentence
4. If the answer is not in these chunks, respond with exactly: NO_INFO
5. Do not add any information from your training data or conversation history

ANSWER:"""
    
    def __init__(self):
        """Initialize Gemini model."""
        # Use gemini_location (region like us-central1), NOT global
        vertexai.init(project=config.project_id, location=config.gemini_location)
        self.model = GenerativeModel("gemini-2.5-pro")
        logger.info(f"Initialized Generator with Gemini at {config.gemini_location}")
    
    def generate(
        self,
        document_id: str,
        document_title: str,
        chunks: List[Dict],
        query: str,
        history: List[Dict]
    ) -> str:
        """Generate answer for single document.
        
        Args:
            document_id: Document ID
            document_title: Document title
            chunks: Chunks from this document only
            query: User query
            history: Conversation history (last 2-3 exchanges)
        
        Returns:
            Generated answer with citations or NO_INFO
        """
        try:
            # Build history context
            history_text = "\n".join([
                f"Q: {h['question']}\nA: {h['answer'][:150]}"
                for h in history[-2:]  # Last 2 exchanges
            ]) if history else "No previous conversation."
            
            # Build chunks text with chunk_ids
            chunks_text = "\n\n".join([
                f"[{chunk.get('chunk_id', f'chunk_{i}')}]\n{chunk['content']}"
                for i, chunk in enumerate(chunks)
            ])
            
            # Build prompt
            prompt = self.GROUNDING_PROMPT.format(
                history=history_text,
                document_title=document_title,
                chunks=chunks_text,
                query=query
            )
            
            # Generate answer
            response = self.model.generate_content(prompt)
            answer = response.text.strip()
            
            logger.info(f"Generated answer for {document_title}: {len(answer)} chars")
            return answer
            
        except Exception as e:
            logger.error(f"Generation failed for {document_id}: {e}")
            return "NO_INFO"
