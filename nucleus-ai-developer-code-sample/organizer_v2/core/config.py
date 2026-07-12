import os

from dotenv import load_dotenv


PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
load_dotenv(os.path.join(PROJECT_ROOT, ".env.local"))


SUPPORTED_FILES = (
    ".docx",
    ".xlsx",
    ".txt",
    ".csv",
    ".pdf",
    ".pptx",
    ".jpg",
    ".jpeg",
    ".png",
    ".webp",
    ".tif",
    ".tiff",
)

IMAGE_FILES = (".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff")
TEXT_FILES = (".docx", ".xlsx", ".txt", ".csv", ".pptx")
OCR_FILES = (".pdf", ".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff")

AI_PROVIDER = os.getenv("AI_PROVIDER", "groq").lower()
AI_API_KEY = os.getenv("AI_API_KEY") or os.getenv("GROQ_API_KEY")
AI_BASE_URL = os.getenv("AI_BASE_URL", "https://api.groq.com/openai/v1")
AI_MODEL = os.getenv("AI_MODEL", "meta-llama/llama-4-scout-17b-16e-instruct")
AI_TIMEOUT_SECONDS = int(os.getenv("AI_TIMEOUT_SECONDS", "120"))
ANALYSIS_VERSION = os.getenv("ANALYSIS_VERSION", "correspondence-v1")

GOOGLE_PROJECT_ID = os.getenv("GOOGLE_PROJECT_ID", "")
GOOGLE_DOCUMENT_AI_LOCATION = os.getenv("GOOGLE_DOCUMENT_AI_LOCATION", os.getenv("GOOGLE_LOCATION", "us"))
GOOGLE_DOCUMENT_AI_PROCESSOR_ID = os.getenv(
    "GOOGLE_DOCUMENT_AI_PROCESSOR_ID",
    os.getenv("GOOGLE_PROCESSOR_ID", ""),
)

ENABLE_POSTGRES = os.getenv("ENABLE_POSTGRES", "false").lower() in ("1", "true", "yes")
CLOUD_SQL_CONNECTION_NAME = os.getenv("CLOUD_SQL_CONNECTION_NAME", "")
DATABASE_POOL_SIZE = max(1, int(os.getenv("DATABASE_POOL_SIZE", "5")))
POSTGRES_CONFIG = {
    "host": os.getenv("POSTGRES_HOST", "localhost"),
    "port": int(os.getenv("POSTGRES_PORT", "5432")),
    "database": os.getenv("POSTGRES_DATABASE", "documents_db"),
    "user": os.getenv("POSTGRES_USER", "postgres"),
    "password": os.getenv("POSTGRES_PASSWORD", ""),
}

ENABLE_GCS = os.getenv("ENABLE_GCS", "false").lower() in ("1", "true", "yes")
GCS_BUCKET = os.getenv("GCS_BUCKET", "")
GCS_PREFIX = os.getenv("GCS_PREFIX", "document-organizer")
GCS_URL_MODE = os.getenv("GCS_URL_MODE", "private").lower()
GCS_SIGNED_URL_EXPIRATION_SECONDS = int(os.getenv("GCS_SIGNED_URL_EXPIRATION_SECONDS", "3600"))

REDIS_URL = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
JOB_QUEUE_NAME = os.getenv("JOB_QUEUE_NAME", "document-organizer:jobs")
SEARCH_CACHE_TTL_SECONDS = max(1, int(os.getenv("SEARCH_CACHE_TTL_SECONDS", "300")))
JOB_ROOT = os.path.abspath(os.getenv("JOB_ROOT", ".uploads"))
JOB_STATUS_TTL_SECONDS = int(os.getenv("JOB_STATUS_TTL_SECONDS", "604800"))
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "50"))
FILE_PROCESSING_CONCURRENCY = max(1, int(os.getenv("FILE_PROCESSING_CONCURRENCY", "3")))
