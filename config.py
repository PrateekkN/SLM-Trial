"""Configuration management for the MVP chatbot."""
import os
import json
import tempfile
from pathlib import Path
from typing import Optional
from dotenv import load_dotenv

# Load environment variables from .env file
# Find project root (where config.py is located) and load .env from there
project_root = Path(__file__).parent.resolve()
env_path = project_root / ".env"
load_dotenv(dotenv_path=env_path, override=True)


class Config:
    """Application configuration loaded from environment variables."""
    
    def __init__(self):
        """Initialize configuration and validate required variables."""
        self._project_id = os.getenv("GCP_PROJECT_ID")
        self._location = os.getenv("GCP_LOCATION")  # For Vertex AI Search (can be "global")
        self._gemini_location = os.getenv("GEMINI_LOCATION", "us-central1")  # For Gemini models (must be a region)
        self._data_store_id = os.getenv("VERTEX_DATA_STORE_ID")
        self._bucket_name = os.getenv("GCS_BUCKET_NAME")
        self._credentials_path = os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
        
        # Set GOOGLE_APPLICATION_CREDENTIALS in environment for Google Cloud libraries
        self._setup_credentials()
        
        self._validate()
    
    def _setup_credentials(self):
        """Set up Google Application Credentials from .env file."""
        # Check if credentials are provided as individual env variables
        cred_type = os.getenv("GOOGLE_APPLICATION_CREDENTIALS_TYPE")
        
        if cred_type:
            # Build JSON from individual environment variables
            credentials_data = {
                "type": cred_type,
                "project_id": os.getenv("GOOGLE_APPLICATION_CREDENTIALS_PROJECT_ID", ""),
                "private_key_id": os.getenv("GOOGLE_APPLICATION_CREDENTIALS_PRIVATE_KEY_ID", ""),
                "private_key": os.getenv("GOOGLE_APPLICATION_CREDENTIALS_PRIVATE_KEY", "").replace("\\n", "\n"),
                "client_email": os.getenv("GOOGLE_APPLICATION_CREDENTIALS_CLIENT_EMAIL", ""),
                "client_id": os.getenv("GOOGLE_APPLICATION_CREDENTIALS_CLIENT_ID", ""),
                "auth_uri": os.getenv("GOOGLE_APPLICATION_CREDENTIALS_AUTH_URI", "https://accounts.google.com/o/oauth2/auth"),
                "token_uri": os.getenv("GOOGLE_APPLICATION_CREDENTIALS_TOKEN_URI", "https://oauth2.googleapis.com/token"),
                "auth_provider_x509_cert_url": os.getenv("GOOGLE_APPLICATION_CREDENTIALS_AUTH_PROVIDER_X509_CERT_URL", "https://www.googleapis.com/oauth2/v1/certs"),
                "client_x509_cert_url": os.getenv("GOOGLE_APPLICATION_CREDENTIALS_CLIENT_X509_CERT_URL", ""),
            }
            
            # Validate required fields
            required_fields = ["type", "project_id", "private_key", "client_email"]
            missing_fields = [field for field in required_fields if not credentials_data.get(field)]
            if missing_fields:
                raise ValueError(
                    f"Missing required credential fields: {', '.join(missing_fields)}. "
                    f"Please check your .env file."
                )
            
            # Create temporary JSON file
            temp_file = tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False)
            json.dump(credentials_data, temp_file, indent=2)
            temp_file.close()
            
            # Set in environment so Google Cloud libraries can use it
            os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = temp_file.name
            self._credentials_path = temp_file.name
            
        elif self._credentials_path:
            # File path provided
            credentials_path = Path(self._credentials_path)
            
            # If relative path, resolve relative to current working directory
            if not credentials_path.is_absolute():
                credentials_path = Path.cwd() / credentials_path
            
            # Convert to absolute path string
            abs_credentials_path = str(credentials_path.resolve())
            
            # Validate file exists
            if not credentials_path.exists():
                raise ValueError(
                    f"Google Application Credentials file not found: {abs_credentials_path}. "
                    f"Please check the GOOGLE_APPLICATION_CREDENTIALS path in your .env file."
                )
            
            # Set in environment so Google Cloud libraries can use it
            os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = abs_credentials_path
            self._credentials_path = abs_credentials_path
    
    def _validate(self):
        """Validate that all required configuration variables are present."""
        missing = []
        
        if not self._project_id:
            missing.append("GCP_PROJECT_ID")
        if not self._location:
            missing.append("GCP_LOCATION")
        if not self._data_store_id:
            missing.append("VERTEX_DATA_STORE_ID")
        # GCS_BUCKET_NAME is optional (only needed for manual uploads)
        
        if missing:
            raise ValueError(
                f"Missing required environment variables: {', '.join(missing)}. "
                f"Please check your .env file or environment configuration."
            )
    
    @property
    def project_id(self) -> str:
        """Google Cloud Project ID."""
        return self._project_id
    
    @property
    def location(self) -> str:
        """GCP location for Vertex AI Search (can be 'global', region name, or numeric location ID)."""
        return self._location
    
    @property
    def gemini_location(self) -> str:
        """GCP location for Gemini models (must be a region like 'us-central1', NOT 'global')."""
        return self._gemini_location
    
    @property
    def data_store_id(self) -> str:
        """Vertex AI Data Store ID."""
        return self._data_store_id
    
    @property
    def bucket_name(self) -> Optional[str]:
        """Google Cloud Storage bucket name (optional)."""
        return self._bucket_name
    
    @property
    def credentials_path(self) -> Optional[str]:
        """Path to Google Application Credentials JSON file."""
        return self._credentials_path


# Global config instance
config = Config()

