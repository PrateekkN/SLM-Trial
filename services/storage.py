"""Google Cloud Storage service for file uploads."""
import os
from datetime import datetime
from typing import List, Optional
from fastapi import UploadFile
from google.cloud import storage
from google.cloud.exceptions import GoogleCloudError
from PyPDF2 import PdfReader
import io

from config import config


class StorageService:
    """Service for managing file uploads to Google Cloud Storage."""
    
    def __init__(self):
        """Initialize Google Cloud Storage client (optional)."""
        self.client = None
        self.bucket = None
        
        if not config.bucket_name:
            return  # GCS not configured, skip initialization
        
        try:
            self.client = storage.Client(project=config.project_id)
            self.bucket = self.client.bucket(config.bucket_name)
        except Exception as e:
            raise RuntimeError(f"Failed to initialize GCS client: {str(e)}")
    
    def upload_file(self, file: UploadFile) -> str:
        """
        Upload a file to Google Cloud Storage.
        
        Args:
            file: FastAPI UploadFile object
            
        Returns:
            GCS URI (gs://bucket/path)
            
        Raises:
            ValueError: If file is not a PDF or GCS not configured
            RuntimeError: If upload fails
        """
        if not self.bucket:
            raise ValueError("GCS bucket not configured. Set GCS_BUCKET_NAME in .env for manual uploads.")
        # Validate file is PDF
        if not file.filename.endswith('.pdf'):
            raise ValueError("Only PDF files are supported")
        
        # Read file content
        content = file.file.read()
        
        # Validate PDF content
        try:
            pdf_reader = PdfReader(io.BytesIO(content))
            if len(pdf_reader.pages) == 0:
                raise ValueError("PDF file appears to be empty")
        except Exception as e:
            raise ValueError(f"Invalid PDF file: {str(e)}")
        
        # Generate timestamped filename
        timestamp = datetime.utcnow().strftime("%Y-%m-%d-%H%M%S")
        safe_filename = file.filename.replace(" ", "_").replace("/", "_")
        gcs_path = f"docs/{timestamp}-{safe_filename}"
        
        try:
            # Upload to GCS
            blob = self.bucket.blob(gcs_path)
            blob.upload_from_string(content, content_type="application/pdf")
            
            # Return GCS URI
            gcs_uri = f"gs://{config.bucket_name}/{gcs_path}"
            return gcs_uri
            
        except GoogleCloudError as e:
            raise RuntimeError(f"Failed to upload file to GCS: {str(e)}")
        except Exception as e:
            raise RuntimeError(f"Unexpected error during upload: {str(e)}")
    
    def list_files(self) -> List[dict]:
        """
        List all files in the GCS bucket.
        
        Returns:
            List of dictionaries with filename and URI
            
        Raises:
            RuntimeError: If listing fails or GCS not configured
        """
        if not self.bucket:
            return []  # Return empty list if GCS not configured
        
        try:
            files = []
            blobs = self.bucket.list_blobs(prefix="docs/")
            
            for blob in blobs:
                if blob.name.endswith('.pdf'):
                    files.append({
                        "filename": blob.name.split("/")[-1],
                        "gcs_uri": f"gs://{config.bucket_name}/{blob.name}",
                        "size": blob.size
                    })
            
            return files
            
        except GoogleCloudError as e:
            raise RuntimeError(f"Failed to list files from GCS: {str(e)}")
        except Exception as e:
            raise RuntimeError(f"Unexpected error listing files: {str(e)}")
    
    def check_connection(self) -> bool:
        """
        Check if GCS connection is working.
        Just checks if client is initialized - doesn't make actual API call.
        
        Returns:
            True if client is initialized, False if not configured or failed
        """
        if not self.bucket:
            return False  # Not configured
        
        try:
            # Just check if client and bucket are initialized
            # Don't make actual API call to avoid hanging
            return self.client is not None and self.bucket is not None
        except Exception:
            return False

