# MVP Chatbot - Setup Guide

A minimal AI chatbot that answers questions from uploaded documents using Google Vertex AI Search.

## Prerequisites

- Python 3.9+
- Google Cloud Project with billing enabled
- `gcloud` CLI installed and configured
- Google Cloud credentials (service account key or application default credentials)

## GCP Setup

### 1. Login and Set Project

```bash
# Login to Google Cloud
gcloud auth application-default login

# Set your project
gcloud config set project YOUR_PROJECT_ID
```

### 2. Enable Required APIs

```bash
# Enable Discovery Engine API (Vertex AI Search)
gcloud services enable discoveryengine.googleapis.com

# Enable Cloud Storage API
gcloud services enable storage.googleapis.com
```

### 3. Create GCS Bucket

```bash
# Create a bucket (replace YOUR_BUCKET_NAME with your desired name)
gsutil mb -l us gs://YOUR_BUCKET_NAME
```

### 4. Create Vertex AI Data Store

**Option A: Using Cloud Console (Recommended for MVP)**

1. Go to [Vertex AI Search Console](https://console.cloud.google.com/gen-app-builder/data-stores)
2. Click **"Create Data Store"**
3. Select **"Cloud Storage"** as the data source
4. Select your bucket created in step 3
5. Configure the data store:
   - Name: Choose a name
   - Location: Select `global` (or your preferred region)
6. Click **"Create"**
7. **Important**: Note the **DATA_STORE_ID** from the URL or data store details page
   - The ID will be in the format: `projects/PROJECT_ID/locations/LOCATION/dataStores/DATA_STORE_ID`
   - You only need the `DATA_STORE_ID` part for the `.env` file

**Option B: Using gcloud CLI**

```bash
# Create data store (replace values as needed)
gcloud alpha discovery-engine data-stores create \
  --location=global \
  --display-name="MVP Chatbot Store" \
  --data-store-solution-types=SEARCH \
  --industry-vertical=GENERIC
```

### 5. Set Up Service Account (Optional but Recommended)

```bash
# Create service account
gcloud iam service-accounts create mvp-chatbot-sa \
  --display-name="MVP Chatbot Service Account"

# Grant necessary permissions
gcloud projects add-iam-policy-binding YOUR_PROJECT_ID \
  --member="serviceAccount:mvp-chatbot-sa@YOUR_PROJECT_ID.iam.gserviceaccount.com" \
  --role="roles/discoveryengine.viewer"

gcloud projects add-iam-policy-binding YOUR_PROJECT_ID \
  --member="serviceAccount:mvp-chatbot-sa@YOUR_PROJECT_ID.iam.gserviceaccount.com" \
  --role="roles/storage.objectAdmin"

# Create and download key
gcloud iam service-accounts keys create service-account-key.json \
  --iam-account=mvp-chatbot-sa@YOUR_PROJECT_ID.iam.gserviceaccount.com
```

## Local Setup

### 1. Install Dependencies

```bash
# Create virtual environment (recommended)
python -m venv venv

# Activate virtual environment
# On Windows:
venv\Scripts\activate
# On Linux/Mac:
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Configure Environment Variables

```bash
# Copy the example environment file
# Windows:
copy env.example .env
# Linux/Mac:
cp env.example .env

# Edit .env and fill in your values
# Windows: notepad .env
# Linux/Mac: nano .env
```

Required variables in `.env`:

```env
GCP_PROJECT_ID=your-project-id
GCP_LOCATION=global
VERTEX_DATA_STORE_ID=your-data-store-id
GCS_BUCKET_NAME=your-bucket-name
GOOGLE_APPLICATION_CREDENTIALS=path/to/service-account-key.json
```

**Note**: `GCP_LOCATION` can be:
- `"global"` (for global data stores)
- A region name like `"us-central1"`, `"us-east1"`, etc.
- A numeric location ID (use the exact value from your GCP Console)

**For `GOOGLE_APPLICATION_CREDENTIALS`, you can use:**

- **Relative path** (relative to project root):
  ```env
  GOOGLE_APPLICATION_CREDENTIALS=service-account-key.json
  GOOGLE_APPLICATION_CREDENTIALS=keys/my-service-account.json
  ```

- **Absolute path**:
  ```env
  GOOGLE_APPLICATION_CREDENTIALS=C:\path\to\service-account-key.json
  GOOGLE_APPLICATION_CREDENTIALS=/home/user/keys/service-account-key.json
  ```

The code will automatically:
- Resolve relative paths to absolute paths
- Validate that the file exists
- Set it in the environment for Google Cloud libraries

**Note**: If using `gcloud auth application-default login`, you can omit `GOOGLE_APPLICATION_CREDENTIALS` and the app will use default credentials.

### 3. Run the Server

```bash
# Run with auto-reload (development)
uvicorn main:app --reload --port 8000

# Run in production mode
uvicorn main:app --host 0.0.0.0 --port 8000
```

The API will be available at: `http://localhost:8000`

API documentation (Swagger UI): `http://localhost:8000/docs`

## Testing

### Option 1: Using the Test Script (Easiest)

```bash
# Install requests library
pip install requests

# Test health and basic query
python test_api.py

# Test with file upload and custom query
python test_api.py sample.pdf "What is the refund policy?"
```

### Option 2: Using curl

#### 1. Check Health

```bash
curl http://localhost:8000/health
```

Expected response:
```json
{
  "status": "healthy",
  "vertex_ai_connected": true,
  "gcs_connected": true
}
```

#### 2. Upload a Document

```bash
curl -X POST http://localhost:8000/upload \
  -F "file=@sample.pdf"
```

Expected response:
```json
{
  "filename": "sample.pdf",
  "gcs_uri": "gs://your-bucket/docs/2026-01-06-103000-sample.pdf",
  "status": "success",
  "message": "Document imported successfully from gs://..."
}
```

**Note**: Document import may take a few minutes. The API will wait for the import to complete.

#### 3. Query Documents

```bash
curl -X POST http://localhost:8000/query \
  -H "Content-Type: application/json" \
  -d "{\"question\": \"What is the refund policy?\", \"max_results\": 5}"
```

Expected response:
```json
{
  "answer": "The refund policy states that...",
  "citations": [
    {
      "source_title": "sample.pdf",
      "source_uri": "gs://your-bucket/docs/...",
      "excerpt": "Relevant text excerpt..."
    }
  ],
  "found_answer": true,
  "response_time_ms": 1234
}
```

#### 4. List Documents

```bash
curl http://localhost:8000/documents
```

Expected response:
```json
{
  "documents": [
    {
      "filename": "2026-01-06-103000-sample.pdf",
      "gcs_uri": "gs://your-bucket/docs/...",
      "size": 123456
    }
  ],
  "count": 1
}
```

### Option 3: Using Postman

1. Import the following collection or create requests manually:

   - **GET** `http://localhost:8000/health`
   - **POST** `http://localhost:8000/upload` (Body > form-data > key: `file`, type: File)
   - **POST** `http://localhost:8000/query` (Body > raw > JSON)
   - **GET** `http://localhost:8000/documents`

2. For file upload in Postman:
   - Select **POST** method
   - Go to **Body** tab
   - Select **form-data**
   - Add key: `file`, type: **File**
   - Click **Select Files** and choose your PDF

### Option 4: Using Swagger UI

Open your browser and go to `http://localhost:8000/docs` for interactive API documentation.

## Troubleshooting

### Authentication Errors

**Error**: `Authentication failed. Please check your Google Cloud credentials.`

**Solutions**:
1. Verify `GOOGLE_APPLICATION_CREDENTIALS` points to a valid service account key file
2. Or run `gcloud auth application-default login`
3. Check that the service account has necessary permissions

### Data Store Not Found

**Error**: `Data store not found: your-data-store-id`

**Solutions**:
1. Verify `VERTEX_DATA_STORE_ID` in `.env` matches the actual data store ID
2. Check the data store exists in [Cloud Console](https://console.cloud.google.com/gen-app-builder/data-stores)
3. Ensure `GCP_LOCATION` matches the data store location

### Permission Denied

**Error**: `Permission denied. Please check service account permissions.`

**Solutions**:
1. Grant the service account these roles:
   - `roles/discoveryengine.viewer` (or `roles/discoveryengine.editor`)
   - `roles/storage.objectAdmin`
2. Wait a few minutes for IAM changes to propagate

### Quota Exceeded

**Error**: `Quota exceeded. Please check your Google Cloud quota limits.`

**Solutions**:
1. Check [Quotas page](https://console.cloud.google.com/iam-admin/quotas) in Cloud Console
2. Request quota increase if needed
3. Wait for quota to reset (usually daily)

### Import Timeout

**Error**: `Import operation timed out. The document may still be processing.`

**Solutions**:
1. Check import status in [Cloud Console](https://console.cloud.google.com/gen-app-builder/data-stores)
2. Large documents may take longer - wait and retry querying
3. Verify the document was uploaded to GCS successfully

### Invalid PDF

**Error**: `Invalid PDF file: ...`

**Solutions**:
1. Ensure the file is a valid PDF
2. Try opening the PDF in a PDF viewer to verify it's not corrupted
3. Check file size (very large files may cause issues)

### GCS Bucket Not Found

**Error**: `Failed to initialize GCS client: ...`

**Solutions**:
1. Verify `GCS_BUCKET_NAME` in `.env` is correct
2. Check the bucket exists: `gsutil ls gs://your-bucket-name`
3. Ensure service account has `storage.objects.*` permissions

## Project Structure

```
mvp-chatbot/
├── main.py                    # FastAPI application
├── requirements.txt           # Python dependencies
├── config.py                 # Configuration management
├── .env.example              # Environment variables template
├── services/
│   ├── vertex_ai.py          # Vertex AI Search integration
│   └── storage.py            # Google Cloud Storage service
├── models/
│   └── schemas.py            # Pydantic models
└── README.md                 # This file
```

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/health` | Health check for Vertex AI and GCS |
| POST | `/upload` | Upload PDF document to GCS and import to Vertex AI |
| POST | `/query` | Query documents and get AI-generated answers |
| GET | `/documents` | List all uploaded documents |

## Next Steps

- Add authentication/authorization
- Implement document deletion
- Add support for more file formats
- Add rate limiting
- Implement caching for frequent queries
- Add frontend UI
- Deploy to Cloud Run or App Engine

## Support

For issues related to:
- **Vertex AI Search**: Check [Discovery Engine documentation](https://cloud.google.com/generative-ai-app-builder/docs)
- **Google Cloud Storage**: Check [GCS documentation](https://cloud.google.com/storage/docs)
- **FastAPI**: Check [FastAPI documentation](https://fastapi.tiangolo.com/)
