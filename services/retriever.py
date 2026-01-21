"""Document retrieval using Vertex AI Search."""
import logging
from typing import List, Dict
from google.cloud import discoveryengine_v1beta as discoveryengine
from google.api_core import exceptions as gcp_exceptions
from config import config

logger = logging.getLogger(__name__)


class Retriever:
    """Retrieve raw chunks from Vertex AI Search.
    
    Vertex AI Search returns results pre-sorted by semantic similarity.
    The ranking order IS the relevance - position 1 is most relevant.
    """
    
    def __init__(self):
        """Initialize Vertex AI Search client."""
        self.search_client = discoveryengine.SearchServiceClient()
        self.serving_config = (
            f"projects/{config.project_id}/"
            f"locations/{config.location}/"
            f"dataStores/{config.data_store_id}/"
            f"servingConfigs/default_search"
        )
        logger.info(f"Initialized Retriever with data store at {config.location}")
    
    def retrieve(self, query: str, max_results: int = 10) -> List[Dict]:
        """Retrieve raw chunks from Vertex AI Search.
        
        Results are returned in order of semantic similarity (best first).
        
        Args:
            query: Search query
            max_results: Maximum number of chunks to retrieve
        
        Returns:
            List of chunks with metadata, ordered by relevance
        """
        try:
            request = discoveryengine.SearchRequest(
                serving_config=self.serving_config,
                query=query,
                page_size=max_results,
                # NO summary_spec - retrieve raw chunks only
            )
            
            logger.info(f"Retrieving chunks for: {query}")
            response = self.search_client.search(request=request)
            
            # Collect results first to know total count
            results_list = list(response.results)
            total = len(results_list)
            
            chunks = []
            for idx, result in enumerate(results_list):
                chunk = self._extract_chunk(result, position=idx, total=total)
                if chunk:
                    chunks.append(chunk)
                    
                    # Log chunk info
                    logger.info(f"Chunk {idx+1}/{total}:")
                    logger.info(f"  doc_id: {chunk['document_id']}")
                    logger.info(f"  section: {chunk['section']}")
                    logger.info(f"  relevance_rank: {idx+1} (best=1)")
                    logger.info(f"  content_preview: {chunk['content'][:80].replace(chr(10), ' ')}...")
            
            logger.info(f"Retrieved {len(chunks)} chunks")
            return chunks
            
        except gcp_exceptions.NotFound:
            logger.error(f"Data store not found: {config.data_store_id}")
            return []
        except Exception as e:
            logger.error(f"Retrieval failed: {e}")
            return []
    
    def _extract_chunk(self, result, position: int = 0, total: int = 1) -> Dict:
        """Extract chunk data from search result.
        
        Firestore document structure:
        - doc_id: "Dispensing_System_Troubleshoot_FULL"
        - content: chunk text
        - section: "Basic Information"
        - chunk_index: 0
        - metadata: { issue_name, issue_type, category, ... }
        
        Args:
            result: Search result from Vertex AI Search
            position: Position in results (0 = most relevant)
            total: Total number of results
        """
        try:
            chunk_data = {
                'chunk_id': '',
                'document_id': '',
                'document_title': '',  # Will use doc_id
                'section': '',
                'page': None,
                'content': '',
                'relevance_rank': position + 1  # 1 = most relevant
            }
            
            # Get document info from struct_data (Firestore format)
            if hasattr(result, 'document') and result.document:
                doc = result.document
                
                if hasattr(doc, 'struct_data') and doc.struct_data:
                    struct_dict = dict(doc.struct_data)
                    
                    # doc_id is the main identifier (use as both ID and title)
                    doc_id = struct_dict.get('doc_id', '')
                    chunk_data['document_id'] = doc_id
                    chunk_data['document_title'] = doc_id  # Use doc_id as title
                    
                    # section (top level)
                    chunk_data['section'] = struct_dict.get('section', '')
                    
                    # chunk_index for chunk_id
                    chunk_index = struct_dict.get('chunk_index')
                    if chunk_index is not None:
                        chunk_data['chunk_id'] = f"chunk_{chunk_index}"
                    
                    # content (top level)
                    chunk_data['content'] = struct_dict.get('content', '')
                    
                    # Optionally get extra metadata if needed
                    metadata = struct_dict.get('metadata', {})
                    if isinstance(metadata, dict):
                        # Can add more fields here if needed
                        pass
            
            # Fallback: get chunk content from result.chunk if struct_data didn't have it
            if not chunk_data['content'] and hasattr(result, 'chunk') and result.chunk:
                if hasattr(result.chunk, 'content'):
                    chunk_data['content'] = result.chunk.content
                if not chunk_data['chunk_id'] and hasattr(result.chunk, 'id'):
                    chunk_data['chunk_id'] = result.chunk.id
            
            return chunk_data if chunk_data['content'] else None
            
        except Exception as e:
            logger.error(f"Error extracting chunk: {e}")
            return None
