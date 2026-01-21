"""Test script for NotebookLM-style RAG chatbot API."""
import requests
import sys
import json

BASE_URL = "http://localhost:8000"


def test_health():
    """Test health endpoint."""
    print("Testing /health endpoint...")
    try:
        response = requests.get(f"{BASE_URL}/health", timeout=10)
        print(f"Status: {response.status_code}")
        print(f"Response: {json.dumps(response.json(), indent=2)}")
        return response.status_code == 200
    except requests.exceptions.Timeout:
        print("Error: Request timed out. Is the server running?")
        return False
    except requests.exceptions.ConnectionError:
        print("Error: Could not connect to server. Make sure server is running on http://localhost:8000")
        return False
    except Exception as e:
        print(f"Error: {e}")
        return False


def test_query(question, session_id=None):
    """Test query endpoint with source-separated responses."""
    print(f"\nQuery: {question}")
    if session_id:
        print(f"Session ID: {session_id}")
    try:
        data = {
            "question": question,
            "max_results": 5
        }
        if session_id:
            data["session_id"] = session_id
            
        response = requests.post(f"{BASE_URL}/query", json=data, timeout=120)
        result = response.json()
        
        print(f"Response time: {result.get('response_time_ms')}ms")
        print(f"Sources found: {len(result.get('sources', []))}")
        
        # Display each source with full content
        for i, source in enumerate(result.get('sources', []), 1):
            print("\n" + "=" * 60)
            print(f"SOURCE {i}: {source['document_title']}")
            print(f"Section: {source['section'] or 'N/A'}")
            print(f"Chunks used: {', '.join(source['chunks_used'])}")
            print("-" * 60)
            print(source['content'])
            print("=" * 60)
        
        if result.get('no_info_sources'):
            print(f"\nDocuments with no relevant info: {', '.join(result.get('no_info_sources'))}")
        
        return response.status_code == 200, result.get("session_id")
    except requests.exceptions.Timeout:
        print("Error: Request timed out (>120s)")
        return False, None
    except Exception as e:
        print(f"Error: {e}")
        return False, None




if __name__ == "__main__":
    print("=" * 60)
    print("Grounded Knowledge Chatbot - Single Query Test")
    print("=" * 60)
    
    if not test_health():
        print("\nHealth check failed. Make sure the server is running.")
        sys.exit(1)
    
    print("Server is healthy.\n")
    
    # Test single query
    question = sys.argv[1] if len(sys.argv) > 1 else "How do I troubleshoot motor issues?"
    test_query(question)
    
    print("\nDone.")

