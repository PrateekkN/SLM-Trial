"""Simple test script for the MVP chatbot API."""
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


def test_upload(file_path):
    """Test upload endpoint."""
    print(f"\nTesting /upload endpoint with {file_path}...")
    try:
        with open(file_path, 'rb') as f:
            files = {'file': (file_path, f, 'application/pdf')}
            response = requests.post(f"{BASE_URL}/upload", files=files)
        print(f"Status: {response.status_code}")
        print(f"Response: {json.dumps(response.json(), indent=2)}")
        return response.status_code == 200
    except Exception as e:
        print(f"Error: {e}")
        return False


def test_query(question, session_id=None):
    """Test query endpoint with conversational support."""
    print(f"\nTesting /query endpoint with question: {question}")
    if session_id:
        print(f"Using session ID: {session_id}")
    try:
        data = {
            "question": question,
            "max_results": 5,
            "enforce_citations": True
        }
        if session_id:
            data["session_id"] = session_id
            
        response = requests.post(f"{BASE_URL}/query", json=data)
        print(f"Status: {response.status_code}")
        result = response.json()
        print(f"Response: {json.dumps(result, indent=2)}")
        
        # Highlight grounding status
        if result.get("needs_escalation"):
            print("\n⚠️  ESCALATION NEEDED: No citations found")
        elif result.get("has_citations"):
            print(f"\n✅ GROUNDED: {len(result.get('citations', []))} citations found")
        
        return response.status_code == 200, result.get("session_id")
    except Exception as e:
        print(f"Error: {e}")
        return False, None


def test_documents():
    """Test documents endpoint."""
    print("\nTesting /documents endpoint...")
    try:
        response = requests.get(f"{BASE_URL}/documents")
        print(f"Status: {response.status_code}")
        print(f"Response: {json.dumps(response.json(), indent=2)}")
        return response.status_code == 200
    except Exception as e:
        print(f"Error: {e}")
        return False




if __name__ == "__main__":
    print("=" * 60)
    print("API Test Script")
    print("=" * 60)
    
    if not test_health():
        print("\n❌ Health check failed. Make sure the server is running.")
        sys.exit(1)
    
    print("\n✅ Health check passed!")
    
    test_documents()
    
    if len(sys.argv) > 1:
        file_path = sys.argv[1]
        test_upload(file_path)
    
    session_id = None
    if len(sys.argv) > 2:
        question = sys.argv[2]
        success, session_id = test_query(question)
        
        if success and session_id:
            print("\n" + "=" * 60)
            print("Testing follow-up...")
            print("=" * 60)
            follow_up = "Can you provide more details?"
            test_query(follow_up, session_id=session_id)
    else:
        success, session_id = test_query("What is this document about?")
    
    print("\n" + "=" * 60)
    print("Tests completed!")
    print("=" * 60)

