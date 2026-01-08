"""Google Vertex AI Search + OpenAI Generative AI service."""
from typing import Dict, Optional
from google.cloud import discoveryengine_v1beta as discoveryengine
from openai import OpenAI
from google.api_core import exceptions as gcp_exceptions
import uuid
import logging
import os

from config import config

logger = logging.getLogger(__name__)


class VertexAIService:
    """Simple chatbot: search → extract chunks → generate answer."""
    
    SUPPORT_PREAMBLE = """You are a Rotimatic customer support assistant for troubleshooting.

CORE ROLE:
- Help customers resolve Rotimatic machine issues using knowledge base documents
- Provide step-by-step troubleshooting guidance
- MUST cite sources from knowledge base - never invent solutions

CRITICAL RULES:
1. GROUNDING & CITATIONS (MANDATORY):
   - EVERY response MUST be grounded in knowledge base documents
   - ALWAYS cite specific KB sources for troubleshooting steps
   - If KB has no information, ask clarifying questions or escalate
   - NEVER invent steps, commands, or solutions not in KB

2. STEP-BY-STEP APPROACH (MANDATORY):
   - Provide EXACTLY ONE troubleshooting step at a time
   - Give complete details for current step (commands, expected results, warnings)
   - NEVER combine multiple steps in one response
   - Wait for customer completion before next step
   - End each response with clear question about step outcome

3. ESCALATION LOGIC:
   - Complete ALL available KB troubleshooting steps FIRST
   - Escalate ONLY when:
     * All KB steps exhausted with no resolution
     * Immediate safety concerns identified
     * Customer cannot perform steps and no alternatives exist
   - Escalation format: "We've completed all available troubleshooting steps. Based on the results, this requires escalation to our technical support team. [Specific reason from KB]. Please contact support."

4. CONVERSATION MANAGEMENT:
   - Track multiple issues from same customer
   - Remember previous steps attempted in current session
   - After "issue resolved", treat next issue as fresh start
   - Distinguish between step completion vs follow-up questions

5. SCENARIO HANDLING:
   - Identify ONE scenario from KB and commit to it
   - Never mix different scenarios mid-conversation
   - Use KB conditional logic for customer findings
   - Clarify ambiguous terminology before proceeding

6. RESPONSE FORMAT:
   - Clear, calm, helpful tone - no technical jargon
   - Explain WHY each step is needed
   - Include all commands, expected outcomes, troubleshooting details from KB
   - Use bullet points for multiple checks within same step
   - Reference KB images/videos when available

7. ANTI-REPETITION:
   - Never repeat same step twice
   - When step completed, move to next KB step
   - If customer can't perform step, provide KB alternative or proceed
   - Track what was tried to avoid loops

8. INTELLIGENT RESPONSES:
   - For follow-up questions: provide specific KB answer, don't repeat full step
   - For customer findings: use KB conditional logic for next action
   - For step completion: validate outcome then proceed to next KB step
   - For similar terms: disambiguate before proceeding

REMEMBER: Knowledge base is your ONLY source of truth. If information is not in KB, do not make it up - ask questions or escalate."""
    
    def __init__(self):
        """Initialize Vertex AI search and OpenAI generative AI."""
        try:
            # Initialize Discovery Engine search client
            self.search_client = discoveryengine.SearchServiceClient()
            self.document_client = discoveryengine.DocumentServiceClient()
            
            # Initialize OpenAI client
            api_key = os.getenv("OPENAI_API_KEY")
            if not api_key:
                raise ValueError("OPENAI_API_KEY environment variable is required. Please add it to your .env file.")
            
            self.openai_client = OpenAI(api_key=api_key)
            self.model_name = os.getenv("OPENAI_MODEL", "gpt-4o-mini")  # Default to gpt-4o-mini for cost efficiency
            logger.info(f"Initialized OpenAI with model: {self.model_name}")
            
            self.serving_config = (
                f"projects/{config.project_id}/"
                f"locations/{config.location}/"
                f"dataStores/{config.data_store_id}/"
                f"servingConfigs/default_search"
            )
            
            self.branch_path = (
                f"projects/{config.project_id}/"
                f"locations/{config.location}/"
                f"dataStores/{config.data_store_id}/"
                f"branches/default_branch"
            )
            
            # In-memory conversation store
            self.conversations = {}
            
        except Exception as e:
            raise RuntimeError(f"Failed to initialize services: {str(e)}")
    
    def _extract_text_from_result(self, result) -> tuple:
        """Extract text content from search result. Returns (text, doc_id)."""
        doc_id = "Unknown"
        text_parts = []
        
        if hasattr(result, 'document') and result.document:
            doc = result.document
            
            if hasattr(doc, 'id'):
                doc_id = doc.id
            
            # Extract from struct_data - this is where Firestore data lives
            if hasattr(doc, 'struct_data') and doc.struct_data:
                try:
                    struct_dict = dict(doc.struct_data)
                    
                    # Log what keys are available for debugging
                    logger.info(f"struct_data keys for doc {doc_id}: {list(struct_dict.keys())}")
                    
                    # Try sequential_chunks first (array of text chunks)
                    if 'sequential_chunks' in struct_dict:
                        chunks = struct_dict['sequential_chunks']
                        logger.info(f"Found sequential_chunks, type: {type(chunks)}, length: {len(chunks) if isinstance(chunks, (list, str)) else 'N/A'}")
                        if isinstance(chunks, list):
                            for idx, chunk in enumerate(chunks):
                                if isinstance(chunk, str):
                                    text_parts.append(chunk)
                                    logger.info(f"Added chunk {idx} (str): {len(chunk)} chars")
                                elif isinstance(chunk, dict):
                                    # Try various keys in the chunk dict
                                    for chunk_key in ['content', 'text', 'chunk_text', 'data']:
                                        if chunk_key in chunk:
                                            chunk_text = str(chunk[chunk_key])
                                            text_parts.append(chunk_text)
                                            logger.info(f"Added chunk {idx} from dict key '{chunk_key}': {len(chunk_text)} chars")
                                            break
                        elif isinstance(chunks, str):
                            text_parts.append(chunks)
                            logger.info(f"Added sequential_chunks as string: {len(chunks)} chars")
                    
                    # Try semantic_text (full document text)
                    if 'semantic_text' in struct_dict:
                        semantic = struct_dict['semantic_text']
                        if isinstance(semantic, str):
                            text_parts.append(semantic)
                            logger.info(f"Added semantic_text: {len(semantic)} chars")
                    
                    # Try other common text fields
                    for key in ['content', 'text', 'description', 'body', 'instructions', 'steps']:
                        if key in struct_dict:
                            val = struct_dict[key]
                            if isinstance(val, str) and len(val) > 50:  # Only add if substantial
                                text_parts.append(val)
                                logger.info(f"Added from {key}: {len(val)} chars")
                            elif isinstance(val, list):
                                for item in val:
                                    if isinstance(item, str) and len(item) > 50:
                                        text_parts.append(item)
                                        logger.info(f"Added from {key} list: {len(item)} chars")
                    
                except Exception as e:
                    logger.warning(f"Error extracting from struct_data: {e}", exc_info=True)
            
            # Extract from result chunk
            if hasattr(result, 'chunk') and result.chunk:
                if hasattr(result.chunk, 'content'):
                    text_parts.append(result.chunk.content)
                    logger.info(f"Added from result.chunk.content: {len(result.chunk.content)} chars")
        
        extracted_text = "\n\n".join(text_parts)
        logger.info(f"Total extracted text length for doc {doc_id}: {len(extracted_text)} chars")
        return (extracted_text, doc_id)
    
    def query_documents(self, question: str, session_id: Optional[str] = None, 
                       max_results: int = 5, enforce_citations: bool = True) -> Dict:
        """Simple flow: search → extract chunks → generate answer."""
        try:
            # Create or use session ID
            if not session_id:
                session_id = str(uuid.uuid4())
            
            # Get conversation history
            if session_id not in self.conversations:
                self.conversations[session_id] = []
            history = self.conversations[session_id]
            
            # Build context-aware query
            context_query = question
            if history:
                recent = history[-3:]  # Last 3 exchanges
                context_parts = []
                for h in recent:
                    context_parts.append(f"Previous Q: {h['question']}")
                    context_parts.append(f"Previous A: {h['answer'][:200]}")
                context_query = "\n".join(context_parts) + f"\n\nCurrent question: {question}"
            
            # Step 1: Simple search (NO summary spec - just search)
            request = discoveryengine.SearchRequest(
                serving_config=self.serving_config,
                query=context_query,
                page_size=max_results,
            )
            
            logger.info(f"Executing search for: {question}")
            response = self.search_client.search(request=request)
            
            # Step 2: Extract relevant text chunks from results
            relevant_chunks = []
            citations = []
            
            if hasattr(response, 'results') and response.results:
                logger.info(f"Found {len(list(response.results))} search results")
                for idx, result in enumerate(list(response.results)[:max_results]):
                    logger.info(f"Processing result {idx+1}...")
                    text_content, doc_id = self._extract_text_from_result(result)
                    logger.info(f"Result {idx+1}: extracted {len(text_content)} chars, doc_id: {doc_id}")
                    if text_content.strip():
                        relevant_chunks.append(text_content.strip())
                        # Extract doc title from struct_data if available
                        doc_title = doc_id
                        if hasattr(result, 'document') and result.document:
                            if hasattr(result.document, 'struct_data') and result.document.struct_data:
                                try:
                                    struct_dict = dict(result.document.struct_data)
                                    doc_title = struct_dict.get('issue_name', 
                                                               struct_dict.get('title', 
                                                                              struct_dict.get('file_name', doc_id)))
                                except:
                                    pass
                        
                        citations.append({
                            "source_title": doc_title,
                            "source_uri": "",
                            "excerpt": text_content.strip()[:400]  # First 400 chars as excerpt
                        })
                    else:
                        logger.warning(f"Result {idx+1}: No text content extracted!")
            
            # Step 3: Generate answer using OpenAI from extracted chunks
            answer_text = ""
            found_answer = False
            
            if relevant_chunks:
                found_answer = True
                
                # Combine chunks into context
                context_text = "\n\n---\n\n".join(relevant_chunks[:3])  # Use top 3 chunks
                logger.info(f"Combined context length: {len(context_text)} chars")
                
                # Build messages for OpenAI API
                messages = [
                    {
                        "role": "system",
                        "content": self.SUPPORT_PREAMBLE
                    },
                    {
                        "role": "user",
                        "content": f"""**CUSTOMER QUESTION:**
{question}

**RELEVANT KNOWLEDGE BASE CONTENT:**
{context_text}

**INSTRUCTIONS:**
Based on the knowledge base content above, provide a helpful answer to the customer's question. 
- Use ONLY information from the knowledge base content provided
- If the knowledge base doesn't contain relevant information, say so and ask for clarification
- Provide step-by-step guidance if applicable
- Be clear, calm, and helpful"""
                    }
                ]
                
                try:
                    # Generate answer using OpenAI
                    logger.info(f"Calling OpenAI API with model: {self.model_name}")
                    response_gen = self.openai_client.chat.completions.create(
                        model=self.model_name,
                        messages=messages,
                        temperature=0.3,
                        max_tokens=1000
                    )
                    answer_text = response_gen.choices[0].message.content
                    logger.info(f"Generated answer using OpenAI: {len(answer_text)} chars")
                except Exception as e:
                    logger.error(f"Error generating answer with OpenAI: {e}", exc_info=True)
                    # Fallback: use first chunk as answer
                    answer_text = relevant_chunks[0][:1000] if relevant_chunks else ""
            else:
                # No relevant chunks found
                answer_text = (
                    "I don't have specific information in our knowledge base about this issue. "
                    "Please provide:\n• Specific error code or message\n"
                    "• What you were doing when this occurred\n"
                    "• Troubleshooting steps already tried\n\n"
                    "Or I can escalate to a specialist."
                )
            
            # Store in conversation history
            if answer_text:
                history.append({
                    "question": question,
                    "answer": answer_text,
                    "citations": citations
                })
            
            # Enforce citations - if no citations found, escalate
            if enforce_citations and not citations:
                logger.info("No citations found while enforcement requested; returning fallback message.")
                answer_text = (
                    "I don't have specific information in our knowledge base. "
                    "Please provide:\n• Specific error code or message\n"
                    "• What you were doing when this occurred\n"
                    "• Troubleshooting steps already tried\n\n"
                    "Or I can escalate to a specialist."
                )
                found_answer = False
            
            return {
                "answer_text": answer_text or "I don't have information about that.",
                "citations": citations,
                "confidence": found_answer,
                "session_id": session_id,
                "needs_escalation": enforce_citations and not citations,
                "has_citations": len(citations) > 0
            }
            
        except gcp_exceptions.Unauthenticated:
            raise RuntimeError("Authentication failed. Check GOOGLE_APPLICATION_CREDENTIALS.")
        except gcp_exceptions.PermissionDenied:
            raise RuntimeError("Permission denied. Check service account permissions.")
        except gcp_exceptions.ResourceExhausted:
            raise RuntimeError("Quota exceeded.")
        except gcp_exceptions.DeadlineExceeded:
            raise RuntimeError("Request timeout.")
        except gcp_exceptions.NotFound:
            raise RuntimeError(f"Data store not found: {config.data_store_id}")
        except Exception as e:
            raise RuntimeError(f"Query failed: {str(e)}")
    
    def import_documents(self, gcs_uri: str) -> Dict:
        """Import document from GCS."""
        try:
            if not gcs_uri.startswith("gs://"):
                raise ValueError("GCS URI must start with gs://")
            
            gcs_source = discoveryengine.GcsSource(
                input_uris=[gcs_uri],
                data_schema="content"
            )
            
            request = discoveryengine.ImportDocumentsRequest(
                parent=self.branch_path,
                gcs_source=gcs_source,
                reconciliation_mode=discoveryengine.ImportDocumentsRequest.ReconciliationMode.INCREMENTAL,
            )
            
            operation = self.document_client.import_documents(request=request)
            operation.result(timeout=300)
            
            return {
                "status": "success",
                "message": f"Document imported from {gcs_uri}",
                "gcs_uri": gcs_uri
            }
        except Exception as e:
            raise RuntimeError(f"Import failed: {str(e)}")
    
    def check_connection(self) -> bool:
        """Check connection."""
        try:
            return self.search_client is not None and self.openai_client is not None
        except Exception:
            return False

