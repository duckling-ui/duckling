# The MIT License (MIT)
#  *
#  * Copyright (c) 2022-present David G. Simmons
#  *
#  * Permission is hereby granted, free of charge, to any person obtaining a copy
#  * of this software and associated documentation files (the "Software"), to deal
#  * in the Software without restriction, including without limitation the rights
#  * to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
#  * copies of the Software, and to permit persons to whom the Software is
#  * furnished to do so, subject to the following conditions:
#  *
#  * The above copyright notice and this permission notice shall be included in all
#  * copies or substantial portions of the Software.
#  *
#  * THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
#  * IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
#  * FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
#  * AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
#  * LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
#  * OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
#  * SOFTWARE.

"""Configuration settings for the Duckling backend."""

import os
import secrets
import sys
import tempfile
from pathlib import Path
from dotenv import load_dotenv
from server_config import get_server_config

# Load .env file from the backend directory
BACKEND_DIR_FOR_ENV = Path(__file__).parent.absolute()
env_path = BACKEND_DIR_FOR_ENV / ".env"
_env_loaded = load_dotenv(dotenv_path=env_path)

# Debug: print whether .env was loaded (only when running directly)
if __name__ != "__main__":
    import sys
    if env_path.exists():
        print(f"[config] Loaded .env from: {env_path}", file=sys.stderr)
    else:
        print(f"[config] WARNING: .env file not found at: {env_path}", file=sys.stderr)

# Base directories
BACKEND_DIR = Path(__file__).parent.absolute()

# Determine if running in Docker (check for /app directory structure)
if BACKEND_DIR == Path("/app"):
    # Running in Docker - use /app as base
    BASE_DIR = BACKEND_DIR
    UPLOAD_FOLDER = Path("/app/uploads")
    OUTPUT_FOLDER = Path("/app/outputs")
    DATA_FOLDER = Path("/app/data")
else:
    # Running locally - use parent of backend as base
    BASE_DIR = BACKEND_DIR.parent.absolute()
    UPLOAD_FOLDER = BASE_DIR / "uploads"
    OUTPUT_FOLDER = BASE_DIR / "outputs"
    DATA_FOLDER = BACKEND_DIR

# Ensure directories exist (with parents to handle Docker volume mounts)
UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)
OUTPUT_FOLDER.mkdir(parents=True, exist_ok=True)
CONTENT_STORE = OUTPUT_FOLDER / "_content"
CONTENT_STORE.mkdir(parents=True, exist_ok=True)
DATA_FOLDER.mkdir(parents=True, exist_ok=True)

# Database configuration
DATABASE_PATH = DATA_FOLDER / "history.db"
DATABASE_URL = f"sqlite:///{DATABASE_PATH}"

# Placeholder values that have shipped in this repo's compose files and docs.
# They are public, so a key equal to one of them offers no protection.
INSECURE_SECRET_KEYS = frozenset({
    "dev-secret-key-change-in-production",
    "please-change-this-secret-key",
    "your-secret-key",
    "change-me",
    "changeme",
})

SECRET_KEY_FILE = DATA_FOLDER / ".secret_key"


def _load_or_create_secret_key(path: Path) -> str:
    """
    Return the persisted random session key, creating it on first start.

    The key is written to a temp file and hard-linked into place, which is
    atomic and fails if the file already exists, so several workers starting
    at once all end up with the same key.
    """
    try:
        existing = path.read_text(encoding="utf-8").strip()
        if existing:
            return existing
    except OSError:
        pass

    candidate = secrets.token_hex(32)
    try:
        fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=".secret_key.")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(candidate)
            os.chmod(tmp_name, 0o600)
            try:
                os.link(tmp_name, path)
            except FileExistsError:
                pass  # another worker won the race; use its key
        finally:
            os.unlink(tmp_name)
        persisted = path.read_text(encoding="utf-8").strip()
        if persisted:
            return persisted
    except OSError as exc:
        print(
            f"[config] WARNING: could not persist session key to {path} ({exc}); "
            "using a per-process key. Set SECRET_KEY to keep sessions stable.",
            file=sys.stderr,
        )
    return candidate


def resolve_secret_key() -> str:
    """Use SECRET_KEY from the environment unless it is missing or a known placeholder."""
    configured = (os.getenv("SECRET_KEY") or "").strip()
    if configured and configured not in INSECURE_SECRET_KEYS:
        return configured
    if configured:
        print(
            "[config] WARNING: SECRET_KEY is a known placeholder value; "
            "ignoring it and using a generated key instead.",
            file=sys.stderr,
        )
    return _load_or_create_secret_key(SECRET_KEY_FILE)


# Flask configuration
class Config:
    """Flask application configuration."""

    SECRET_KEY = resolve_secret_key()
    # Off unless explicitly enabled: debug mode exposes the Werkzeug debugger.
    DEBUG = os.getenv("DEBUG", "false").lower() == "true"

    # File upload settings
    MAX_CONTENT_LENGTH = int(os.getenv("MAX_CONTENT_LENGTH", 100 * 1024 * 1024))  # 100MB default
    UPLOAD_FOLDER = str(UPLOAD_FOLDER)
    OUTPUT_FOLDER = str(OUTPUT_FOLDER)

    # Allowed file extensions
    ALLOWED_EXTENSIONS = {
        "pdf", "docx", "pptx", "xlsx", "html", "htm",
        "md", "markdown", "MD", "csv", "png", "jpg", "jpeg",
        "tiff", "tif", "gif", "webp", "bmp",
        "wav", "mp3", "vtt", "xml", "json", "txt", "asciidoc", "adoc",
        "odt", "ods", "odp", "epub", "tex", "latex", "eml", "msg", "dclx",
        "mp4", "mov", "mkv", "doc", "ppt", "xls"
    }

    # Database
    SQLALCHEMY_DATABASE_URI = DATABASE_URL
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    # Env var wins; falls back to api_key from DUCKLING_CONFIG_FILE.
    API_KEY = get_server_config(BACKEND_DIR.parent).get("api_key", "") or ""
    CONFIG_FILE = os.getenv("DUCKLING_CONFIG_FILE", "")
    ENGINE_KIND = os.getenv("DUCKLING_ENGINE_KIND", "local")
    RQ_REDIS_URL = os.getenv("DUCKLING_RQ_REDIS_URL", "redis://redis:6379/0")
    RAY_ADDRESS = os.getenv("DUCKLING_RAY_ADDRESS", "")
    LOG_LEVEL = os.getenv("DUCKLING_LOG_LEVEL", "INFO")
    LOG_FORMAT = os.getenv("DUCKLING_LOG_FORMAT", "text")
    CORS_ORIGINS = get_server_config(BACKEND_DIR.parent).get("cors_origins", ["http://localhost:3000", "http://localhost:5173", "http://127.0.0.1:3000", "http://127.0.0.1:5173"])

    # Rate limiting (see rate_limit.py).
    RATELIMIT_ENABLED = os.getenv("DUCKLING_RATELIMIT_ENABLED", "true").lower() == "true"
    RATELIMIT_API_DEFAULT = os.getenv("DUCKLING_RATELIMIT_DEFAULT", "600 per minute")
    RATELIMIT_CONVERT = os.getenv("DUCKLING_RATELIMIT_CONVERT", "30 per minute")
    RATELIMIT_HEAVY = os.getenv("DUCKLING_RATELIMIT_HEAVY", "5 per minute")
    RATELIMIT_STORAGE_URI = os.getenv("DUCKLING_RATELIMIT_STORAGE_URI", "memory://")
    RATELIMIT_HEADERS_ENABLED = True
    # If the shared store (e.g. Redis) is unreachable, keep limiting per process
    # instead of failing requests or silently dropping the limit.
    RATELIMIT_IN_MEMORY_FALLBACK_ENABLED = True
    # Reverse proxies in front of the backend whose X-Forwarded-For entry is trusted.
    TRUSTED_PROXIES = max(0, int(os.getenv("DUCKLING_TRUSTED_PROXIES", "0")))


class DevelopmentConfig(Config):
    """Development configuration."""


class ProductionConfig(Config):
    """Production configuration."""
    DEBUG = False


class TestingConfig(Config):
    """Testing configuration."""
    TESTING = True
    DEBUG = True
    RATELIMIT_ENABLED = False
    DATABASE_PATH = BACKEND_DIR / "test_history.db"
    SQLALCHEMY_DATABASE_URI = f"sqlite:///{DATABASE_PATH}"


# Configuration mapping
config_map = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
    "testing": TestingConfig,
    "default": DevelopmentConfig
}


def get_config():
    """Get configuration based on environment."""
    env = os.getenv("FLASK_ENV", "development")
    return config_map.get(env, DevelopmentConfig)


# Default conversion settings - comprehensive settings for all Docling features
DEFAULT_CONVERSION_SETTINGS = {
    "pipeline": {
        "kind": "standard",  # standard, vlm, asr
        "vlm_preset": "default",
        "vlm_custom_config": None,
        # Prefer native PDF text over OCR replacement when Docling supports it (issue #68).
        "force_backend_text": False,
    },
    "pdf": {
        # Parser backend (Docling). All stock backends share the PDFium page-image family.
        "pdf_backend": "docling_parse",
        # Page-image renderer for OCR/VLM: auto | docling_default | pymupdf (issue #68).
        "page_renderer": "auto",
        "image_export_mode": "placeholder",  # placeholder, embedded, referenced
        "do_pdf_heading_hierarchy": False,
        "pdf_heading_hierarchy_options": {
            "use_bookmarks": True,
            "use_numbering": True,
            "use_style": True,
            "max_level": 6,
        },
    },
    "ocr": {
        "enabled": True,
        "language": "en",
        "backend": "ocrmac",  # ocrmac (macOS native), easyocr, tesseract, rapidocr
        "mode": "default",  # Docling OcrMode: default, full_page, layout_regions, pdf_aware_layout_regions
        "scale": 3.0,  # OCR render scale (72 DPI × scale); Docling default is 3.0
        "force_full_page_ocr": False,  # Deprecated shim → mode=full_page when True
        "use_gpu": False,
        "confidence_threshold": 0.5,
        # When OCR fails: False (default) fails the conversion; True converts
        # without OCR and reports a warning (issue #67).
        "allow_fallback_without_ocr": False,
    },
    "tables": {
        "enabled": True,
        "structure_extraction": True,
        "mode": "accurate",  # fast, accurate
        "do_cell_matching": True
    },
    "images": {
        "extract": True,
        "classify": True,
        "generate_page_images": False,
        "generate_picture_images": True,
        "generate_table_images": True,
        "images_scale": 1.0
    },
    "enrichment": {
        "code_enrichment": False,  # Enhance code blocks with language detection
        "formula_enrichment": False,  # Extract LaTeX from mathematical formulas
        "picture_classification": False,  # Classify images (figure, chart, etc.)
        "picture_description": False,  # Generate captions using vision-language models
        "chart_extraction": False,
        "picture_description_preset": None,
        "picture_description_custom_config": None,
        "code_formula_preset": None,
        "code_formula_custom_config": None,
        "picture_classification_preset": None,
        "layout_preset": None,
        "table_structure_preset": None,
    },
    "output": {
        "default_format": "markdown"
    },
    "performance": {
        "device": "auto",  # auto, cpu, cuda, mps
        "num_threads": 4,
        "document_timeout": None  # None means no timeout
    },
    "chunking": {
        "enabled": False,
        "chunker": "hybrid",  # hybrid, hierarchical
        "chunking_preset": None,
        "max_tokens": 512,
        "merge_peers": True,
        "tokenizer": "sentence-transformers/all-MiniLM-L6-v2",
        "use_markdown_tables": False,
        "use_markdown_images": False,
        "image_placeholder": "[image]",
        "include_raw_text": False,
    },
}

# Supported input formats
SUPPORTED_INPUT_FORMATS = [
    {"id": "pdf", "name": "PDF Document", "extensions": [".pdf"], "icon": "document"},
    {"id": "docx", "name": "Microsoft Word", "extensions": [".docx"], "icon": "document"},
    {"id": "pptx", "name": "PowerPoint", "extensions": [".pptx"], "icon": "presentation"},
    {"id": "xlsx", "name": "Excel Spreadsheet", "extensions": [".xlsx"], "icon": "spreadsheet"},
    {"id": "html", "name": "HTML", "extensions": [".html", ".htm"], "icon": "code"},
    {"id": "md", "name": "Markdown", "extensions": [".md", ".markdown", ".MD"], "icon": "document"},
    {"id": "image", "name": "Image", "extensions": [".png", ".jpg", ".jpeg", ".tiff", ".tif", ".gif", ".webp", ".bmp"], "icon": "image"},
    {"id": "asciidoc", "name": "AsciiDoc", "extensions": [".asciidoc", ".adoc"], "icon": "document"},
    {"id": "email", "name": "Email", "extensions": [".eml", ".msg"], "icon": "document"},
    {"id": "epub", "name": "EPUB", "extensions": [".epub"], "icon": "document"},
    {"id": "latex", "name": "LaTeX", "extensions": [".tex", ".latex"], "icon": "document"},
    {"id": "odt", "name": "OpenDocument Text", "extensions": [".odt"], "icon": "document"},
    {"id": "ods", "name": "OpenDocument Spreadsheet", "extensions": [".ods"], "icon": "spreadsheet"},
    {"id": "odp", "name": "OpenDocument Presentation", "extensions": [".odp"], "icon": "presentation"},
    {"id": "dclx", "name": "Docling Exchange", "extensions": [".dclx"], "icon": "document"},
    {"id": "audio", "name": "Audio", "extensions": [".wav", ".mp3"], "icon": "audio"},
    {"id": "video", "name": "Video", "extensions": [".mp4", ".mov", ".mkv"], "icon": "video"},
    {"id": "vtt", "name": "WebVTT", "extensions": [".vtt"], "icon": "document"},
    {"id": "xml_pubmed", "name": "PubMed XML", "extensions": [".xml"], "icon": "document"},
    {"id": "xml_uspto", "name": "USPTO Patent XML", "extensions": [".xml"], "icon": "document"},
]

# Supported output formats
SUPPORTED_OUTPUT_FORMATS = [
    {"id": "markdown", "name": "Markdown", "extension": ".md", "mime_type": "text/markdown"},
    {"id": "html", "name": "HTML", "extension": ".html", "mime_type": "text/html"},
    {"id": "json", "name": "JSON", "extension": ".json", "mime_type": "application/json"},
    {"id": "text", "name": "Plain Text", "extension": ".txt", "mime_type": "text/plain"},
    {"id": "doctags", "name": "DocTags", "extension": ".doctags", "mime_type": "text/plain"},
    {"id": "doclang", "name": "DocLang", "extension": ".dclg.xml", "mime_type": "application/xml"},
    {"id": "dclx", "name": "DCLX", "extension": ".dclx", "mime_type": "application/octet-stream"},
    {"id": "yaml", "name": "YAML", "extension": ".yaml", "mime_type": "application/yaml"},
    {"id": "html_split_page", "name": "HTML (Split by Page)", "extension": ".html", "mime_type": "text/html"},
    {"id": "vtt", "name": "WebVTT", "extension": ".vtt", "mime_type": "text/vtt"},
    {"id": "document_tokens", "name": "Document Tokens", "extension": ".tokens.json", "mime_type": "application/json"},
]

# OCR backend options
OCR_BACKENDS = [
    {"id": "easyocr", "name": "EasyOCR", "description": "General-purpose OCR with GPU support"},
    {"id": "tesseract", "name": "Tesseract", "description": "Classic OCR engine"},
    {"id": "ocrmac", "name": "macOS Vision", "description": "Native macOS OCR (Mac only)"},
    {"id": "rapidocr", "name": "RapidOCR", "description": "Fast OCR with ONNX runtime"},
]

# Accelerator device options
ACCELERATOR_DEVICES = [
    {"id": "auto", "name": "Auto", "description": "Automatically select best device"},
    {"id": "cpu", "name": "CPU", "description": "Use CPU only"},
    {"id": "cuda", "name": "NVIDIA GPU", "description": "Use CUDA-enabled GPU"},
    {"id": "mps", "name": "Apple Silicon", "description": "Use Apple Metal Performance Shaders"},
]

# Table structure modes
TABLE_MODES = [
    {"id": "fast", "name": "Fast", "description": "Faster but less accurate table detection"},
    {"id": "accurate", "name": "Accurate", "description": "More precise table structure recognition"},
]

# Supported OCR languages
OCR_LANGUAGES = [
    {"code": "en", "name": "English"},
    {"code": "de", "name": "German"},
    {"code": "fr", "name": "French"},
    {"code": "es", "name": "Spanish"},
    {"code": "it", "name": "Italian"},
    {"code": "pt", "name": "Portuguese"},
    {"code": "nl", "name": "Dutch"},
    {"code": "pl", "name": "Polish"},
    {"code": "ru", "name": "Russian"},
    {"code": "ja", "name": "Japanese"},
    {"code": "zh", "name": "Chinese (Simplified)"},
    {"code": "zh-tw", "name": "Chinese (Traditional)"},
    {"code": "ko", "name": "Korean"},
    {"code": "ar", "name": "Arabic"},
    {"code": "hi", "name": "Hindi"},
    {"code": "th", "name": "Thai"},
    {"code": "vi", "name": "Vietnamese"},
    {"code": "tr", "name": "Turkish"},
    {"code": "uk", "name": "Ukrainian"},
    {"code": "cs", "name": "Czech"},
    {"code": "el", "name": "Greek"},
    {"code": "he", "name": "Hebrew"},
    {"code": "id", "name": "Indonesian"},
    {"code": "ms", "name": "Malay"},
    {"code": "sv", "name": "Swedish"},
    {"code": "da", "name": "Danish"},
    {"code": "fi", "name": "Finnish"},
    {"code": "no", "name": "Norwegian"},
]

SERVER_CONFIG = get_server_config(BACKEND_DIR.parent)

