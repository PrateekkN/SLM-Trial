"""Session management using Firestore."""
import logging
from typing import List, Optional, Dict
from datetime import datetime
from google.cloud import firestore
from config import config

logger = logging.getLogger(__name__)


class SessionManager:
    """Manage conversation sessions in Firestore."""
    
    def __init__(self):
        """Initialize Firestore client."""
        self.db = firestore.Client(project=config.project_id)
        self.collection = self.db.collection('sessions')
        logger.info("Initialized SessionManager with Firestore")
    
    def get_history(self, session_id: str, limit: int = 3) -> List[Dict]:
        """Get conversation history for session.
        
        Args:
            session_id: Session ID
            limit: Number of recent exchanges to retrieve
        
        Returns:
            List of conversation exchanges (question, answer)
        """
        try:
            doc_ref = self.collection.document(session_id)
            doc = doc_ref.get()
            
            if not doc.exists:
                return []
            
            data = doc.to_dict()
            history = data.get('history', [])
            
            # Return last N exchanges
            return history[-limit:] if history else []
            
        except Exception as e:
            logger.error(f"Error getting history for session {session_id}: {e}")
            return []
    
    def add_exchange(self, session_id: str, question: str, answer: str, sources: List[Dict]):
        """Add conversation exchange to session history.
        
        Args:
            session_id: Session ID
            question: User question
            answer: Generated answer
            sources: Source blocks used
        """
        try:
            doc_ref = self.collection.document(session_id)
            doc = doc_ref.get()
            
            exchange = {
                'question': question,
                'answer': answer,
                'sources': sources,
                'timestamp': datetime.utcnow().isoformat()
            }
            
            if doc.exists:
                # Append to existing history
                doc_ref.update({
                    'history': firestore.ArrayUnion([exchange]),
                    'updated_at': firestore.SERVER_TIMESTAMP
                })
            else:
                # Create new session
                doc_ref.set({
                    'history': [exchange],
                    'created_at': firestore.SERVER_TIMESTAMP,
                    'updated_at': firestore.SERVER_TIMESTAMP,
                    'cached_docs': []
                })
            
            logger.info(f"Added exchange to session {session_id}")
            
        except Exception as e:
            logger.error(f"Error adding exchange to session {session_id}: {e}")
    
    def get_cached_docs(self, session_id: str) -> List[str]:
        """Get list of cached document IDs for session."""
        try:
            doc_ref = self.collection.document(session_id)
            doc = doc_ref.get()
            
            if doc.exists:
                return doc.to_dict().get('cached_docs', [])
            return []
            
        except Exception as e:
            logger.error(f"Error getting cached docs for session {session_id}: {e}")
            return []
    
    def add_cached_doc(self, session_id: str, doc_id: str):
        """Add document to cached list for session."""
        try:
            doc_ref = self.collection.document(session_id)
            doc_ref.update({
                'cached_docs': firestore.ArrayUnion([doc_id])
            })
            logger.info(f"Added cached doc {doc_id} to session {session_id}")
            
        except Exception as e:
            logger.error(f"Error adding cached doc: {e}")
