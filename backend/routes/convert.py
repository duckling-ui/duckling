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

"""Conversion API endpoints."""

import os
import json
import tempfile
import requests
import re
import uuid
import base64
from pathlib import Path
from urllib.parse import urlparse, unquote, urljoin
from flask import Blueprint, request, jsonify, send_file
from werkzeug.exceptions import BadRequest, NotFound
import logging

from services.converter import converter_service, ConversionStatus
from services.file_manager import file_manager
from services.history import history_service
from config import DEFAULT_CONVERSION_SETTINGS, OUTPUT_FOLDER, BACKEND_DIR
from routes.settings import load_settings
from models.conversion_options import merge_settings
from utils.security import validate_job_id, get_validated_output_dir, safe_http_get
from rate_limit import convert_limit, limiter

logger = logging.getLogger(__name__)

convert_bp = Blueprint("convert", __name__)

# Settings file path (same as in settings.py)
SETTINGS_FILE = BACKEND_DIR / "user_settings.json"

def load_user_settings() -> dict:
    """Load user settings from database (per session) or return defaults."""
    # Use the same session-based settings loader from settings.py
    return load_settings()


def _apply_job_options(settings: dict, payload: dict) -> dict:
    """Apply per-job options supported by parity plan."""
    page_range = payload.get("page_range")
    if isinstance(page_range, str):
        try:
            page_range = json.loads(page_range)
        except Exception:
            page_range = None
    if isinstance(page_range, list) and len(page_range) == 2:
        settings["page_range"] = page_range
    to_formats = payload.get("to_formats")
    if isinstance(to_formats, str):
        try:
            to_formats = json.loads(to_formats)
        except Exception:
            to_formats = None
    if isinstance(to_formats, list) and to_formats:
        settings["requested_output_formats"] = to_formats
    return settings


# Allowed extensions for URL downloads (same as file uploads)
ALLOWED_EXTENSIONS = {
    '.pdf', '.docx', '.pptx', '.xlsx', '.html', '.htm',
    '.md', '.markdown', '.csv', '.png', '.jpg', '.jpeg',
    '.tiff', '.tif', '.gif', '.webp', '.bmp', '.wav', '.mp3',
    '.vtt', '.xml', '.asciidoc', '.adoc', '.txt',
    '.odt', '.ods', '.odp', '.epub', '.tex', '.latex',
    '.eml', '.msg', '.dclx', '.mp4', '.mov', '.mkv',
    '.doc', '.ppt', '.xls'
}

# Maximum URL download size (100MB)
MAX_URL_DOWNLOAD_SIZE = 100 * 1024 * 1024

# Maximum items accepted by one batch request. Each item starts a conversion
# (and, for URLs, a synchronous download), so an unbounded list is a cheap DoS.
MAX_BATCH_ITEMS = max(1, int(os.getenv("DUCKLING_MAX_BATCH_ITEMS", "50")))

# Maximum remote images fetched while pre-processing one HTML page.
MAX_HTML_IMAGES = 100


def _safe_http_get(url: str, **kwargs) -> "requests.Response":
    """
    SSRF-safe GET: every hop (including redirects) is validated and the
    connection is pinned to the validated address. Raises BadRequest if the
    URL, or anything it redirects to, is unsafe.
    """
    return safe_http_get(url, **kwargs)


def download_from_url(url: str) -> tuple[str, str, int]:
    """
    Download a document from a URL.

    Args:
        url: The URL to download from

    Returns:
        Tuple of (saved_path, filename, file_size)

    Raises:
        BadRequest: If the URL is invalid or the file type is not allowed
    """
    # Validate URL (scheme + SSRF check)
    try:
        parsed = urlparse(url)
        if parsed.scheme not in ('http', 'https'):
            raise BadRequest("Only HTTP and HTTPS URLs are supported")
    except Exception:
        raise BadRequest("Invalid URL format")

    # Extract filename from URL
    path = unquote(parsed.path)
    filename = os.path.basename(path) or "document"

    # Try to get extension from URL path
    ext = os.path.splitext(filename)[1].lower()

    # Download with streaming to check size (SSRF-safe)
    try:
        response = _safe_http_get(url, stream=True, timeout=30, allow_redirects=True)
        response.raise_for_status()
    except requests.exceptions.Timeout:
        raise BadRequest("URL download timed out")
    except requests.exceptions.RequestException as e:
        raise BadRequest(f"Failed to download from URL: {str(e)}")

    # Check content length if available
    content_length = response.headers.get('content-length')
    if content_length and int(content_length) > MAX_URL_DOWNLOAD_SIZE:
        raise BadRequest(f"File too large. Maximum size: {MAX_URL_DOWNLOAD_SIZE // (1024*1024)}MB")

    # Try to get filename from Content-Disposition header
    content_disposition = response.headers.get('content-disposition', '')
    if 'filename=' in content_disposition:
        import re
        match = re.search(r'filename[*]?=["\']?([^"\';]+)', content_disposition)
        if match:
            filename = match.group(1)
            ext = os.path.splitext(filename)[1].lower()

    # Try to infer extension from content-type if not in URL
    if not ext:
        content_type = response.headers.get('content-type', '').split(';')[0].strip()
        type_to_ext = {
            'application/pdf': '.pdf',
            'application/vnd.openxmlformats-officedocument.wordprocessingml.document': '.docx',
            'application/vnd.openxmlformats-officedocument.presentationml.presentation': '.pptx',
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': '.xlsx',
            'text/html': '.html',
            'text/markdown': '.md',
            'text/csv': '.csv',
            'text/plain': '.txt',
            'image/png': '.png',
            'image/jpeg': '.jpg',
            'image/gif': '.gif',
            'image/webp': '.webp',
            'application/xml': '.xml',
            'text/xml': '.xml',
        }
        ext = type_to_ext.get(content_type, '')
        if ext and not filename.endswith(ext):
            filename = filename + ext

    # Validate extension
    if ext.lower() not in ALLOWED_EXTENSIONS:
        raise BadRequest(f"File type '{ext}' not allowed. Allowed types: {', '.join(sorted(ALLOWED_EXTENSIONS))}")

    # Download to temp file then save via file_manager
    downloaded_size = 0
    chunks = []

    for chunk in response.iter_content(chunk_size=8192):
        downloaded_size += len(chunk)
        if downloaded_size > MAX_URL_DOWNLOAD_SIZE:
            raise BadRequest(f"File too large. Maximum size: {MAX_URL_DOWNLOAD_SIZE // (1024*1024)}MB")
        chunks.append(chunk)

    content = b''.join(chunks)

    # Save using file_manager
    saved_path, safe_filename, file_size = file_manager.save_upload_from_bytes(
        content, filename
    )

    return saved_path, filename, file_size


def download_image(img_url: str, base_url: str, timeout: int = 10) -> tuple[bytes, str] | None:
    """
    Download an image from a URL.

    Args:
        img_url: The image URL (can be relative or absolute)
        base_url: The base URL of the page for resolving relative URLs
        timeout: Request timeout in seconds

    Returns:
        Tuple of (image_bytes, content_type) or None if download fails
    """
    try:
        # Handle relative URLs
        if not img_url.startswith(('http://', 'https://', 'data:')):
            img_url = urljoin(base_url, img_url)

        # Skip data URIs (already embedded)
        if img_url.startswith('data:'):
            return None

        # SSRF prevention: validate and request in one place
        response = _safe_http_get(img_url, timeout=timeout, stream=True)
        response.raise_for_status()

        # Check content type is an image
        content_type = response.headers.get('content-type', '').split(';')[0].strip()
        if not content_type.startswith('image/'):
            return None

        # Limit image size to 10MB
        content_length = response.headers.get('content-length')
        if content_length and int(content_length) > 10 * 1024 * 1024:
            return None

        # Download image
        chunks = []
        total_size = 0
        for chunk in response.iter_content(chunk_size=8192):
            total_size += len(chunk)
            if total_size > 10 * 1024 * 1024:  # 10MB limit
                return None
            chunks.append(chunk)

        return b''.join(chunks), content_type
    except Exception as e:
        print(f"[download_image] Failed to download {img_url}: {e}")
        return None


def extract_and_download_images_from_html(html_content: bytes, base_url: str, job_id: str) -> tuple[bytes, list[dict]]:
    """
    Extract images from HTML, download them, and optionally embed them.

    Args:
        html_content: The HTML content as bytes
        base_url: The base URL of the page
        job_id: The job ID for saving images (must be pre-validated, e.g. UUID)

    Returns:
        Tuple of (modified_html_content, list of extracted images info)
    """
    validate_job_id(job_id)
    output_dir = get_validated_output_dir(job_id, OUTPUT_FOLDER)

    try:
        html_str = html_content.decode('utf-8', errors='replace')
    except Exception:
        html_str = html_content.decode('latin-1', errors='replace')

    # ReDoS mitigation: limit HTML size before regex processing (max 5MB)
    if len(html_str) > 5 * 1024 * 1024:
        return html_content, []

    # Create output directory for images (output_dir is validated)
    images_dir = output_dir / "images"
    images_dir.mkdir(parents=True, exist_ok=True)

    extracted_images = []
    image_count = 0

    # Find all img tags with src attribute (handles both quoted and unquoted values)
    # Pattern explanation:
    # - <img\s+ : matches <img followed by whitespace
    # - [^>]* : matches any attributes before src
    # - src= : matches the src attribute
    # - (["\']?) : captures optional quote character (group 1)
    # - ([^"\'\s>]+) : captures the URL (group 2) - stops at quote, space, or >
    # - \1 : matches the same quote character (if any)
    # - [^>]* : matches any remaining attributes
    # - > : matches the closing bracket
    img_pattern = re.compile(r'<img\s+[^>]*src=(["\']?)([^"\'\s>]+)\1[^>]*>', re.IGNORECASE)

    def replace_image(match):
        nonlocal image_count
        full_tag = match.group(0)
        img_url = match.group(2)  # URL is now in group 2

        # Skip data URIs
        if img_url.startswith('data:'):
            return full_tag

        # Cap outbound fetches per page
        if image_count >= MAX_HTML_IMAGES:
            return full_tag

        # Download the image
        result = download_image(img_url, base_url)
        if result is None:
            return full_tag

        img_bytes, content_type = result
        image_count += 1

        # Determine extension from content type
        ext_map = {
            'image/png': '.png',
            'image/jpeg': '.jpg',
            'image/gif': '.gif',
            'image/webp': '.webp',
            'image/svg+xml': '.svg',
            'image/bmp': '.bmp',
        }
        ext = ext_map.get(content_type, '.png')

        # Save image to disk
        img_filename = f"image_{image_count}{ext}"
        img_path = images_dir / img_filename
        img_path.write_bytes(img_bytes)

        # Track extracted image
        extracted_images.append({
            "id": image_count,
            "filename": img_filename,
            "path": str(img_path),
            "original_url": img_url,
            "caption": "",
            "label": None
        })

        print(f"[extract_images] Downloaded image {image_count}: {img_url[:80]}...")

        # Embed as base64 data URI in the HTML
        b64_data = base64.b64encode(img_bytes).decode('ascii')
        data_uri = f"data:{content_type};base64,{b64_data}"

        # Replace src in the tag (handles both quoted and unquoted)
        # First try quoted, then unquoted
        new_tag = re.sub(r'src=["\'][^"\']+["\']', f'src="{data_uri}"', full_tag)
        if new_tag == full_tag:
            # No quoted src found, try unquoted
            new_tag = re.sub(r'src=([^\s>]+)', f'src="{data_uri}"', full_tag)
        return new_tag

    # Process all images
    modified_html = img_pattern.sub(replace_image, html_str)

    # Also handle srcset attributes
    srcset_pattern = re.compile(r'srcset=["\']([^"\']+)["\']', re.IGNORECASE)
    # Remove srcset to avoid browser trying to load original URLs
    modified_html = srcset_pattern.sub('', modified_html)

    # Also handle background-image in style attributes
    bg_pattern = re.compile(r'background-image:\s*url\(["\']?([^"\')\s]+)["\']?\)', re.IGNORECASE)

    def replace_bg_image(match):
        nonlocal image_count
        full_match = match.group(0)
        img_url = match.group(1)

        if img_url.startswith('data:'):
            return full_match

        if image_count >= MAX_HTML_IMAGES:
            return full_match

        result = download_image(img_url, base_url)
        if result is None:
            return full_match

        img_bytes, content_type = result
        image_count += 1

        ext_map = {
            'image/png': '.png',
            'image/jpeg': '.jpg',
            'image/gif': '.gif',
            'image/webp': '.webp',
        }
        ext = ext_map.get(content_type, '.png')

        img_filename = f"image_{image_count}{ext}"
        img_path = images_dir / img_filename
        img_path.write_bytes(img_bytes)

        extracted_images.append({
            "id": image_count,
            "filename": img_filename,
            "path": str(img_path),
            "original_url": img_url,
            "caption": "",
            "label": "background"
        })

        b64_data = base64.b64encode(img_bytes).decode('ascii')
        return f'background-image: url("data:{content_type};base64,{b64_data}")'

    modified_html = bg_pattern.sub(replace_bg_image, modified_html)

    print(f"[extract_images] Extracted {len(extracted_images)} images from HTML")

    return modified_html.encode('utf-8'), extracted_images


def download_from_url_with_images(url: str, job_id: str = None) -> tuple[str, str, int, list[dict]]:
    """
    Download a document from a URL, extracting and embedding images for HTML.

    Args:
        url: The URL to download from
        job_id: Optional job ID for saving images (will be generated if not provided)

    Returns:
        Tuple of (saved_path, filename, file_size, extracted_images)

    Raises:
        BadRequest: If the URL is invalid or the file type is not allowed
    """
    # Validate URL (scheme + SSRF check)
    try:
        parsed = urlparse(url)
        if parsed.scheme not in ('http', 'https'):
            raise BadRequest("Only HTTP and HTTPS URLs are supported")
    except Exception:
        raise BadRequest("Invalid URL format")

    # Extract filename from URL
    path = unquote(parsed.path)
    filename = os.path.basename(path) or "document"

    # Try to get extension from URL path
    ext = os.path.splitext(filename)[1].lower()

    # Download with streaming to check size (SSRF-safe)
    try:
        response = _safe_http_get(url, stream=True, timeout=30, allow_redirects=True)
        response.raise_for_status()
    except requests.exceptions.Timeout:
        raise BadRequest("URL download timed out")
    except requests.exceptions.RequestException as e:
        raise BadRequest(f"Failed to download from URL: {str(e)}")

    # Check content length if available
    content_length = response.headers.get('content-length')
    if content_length and int(content_length) > MAX_URL_DOWNLOAD_SIZE:
        raise BadRequest(f"File too large. Maximum size: {MAX_URL_DOWNLOAD_SIZE // (1024*1024)}MB")

    # Try to get filename from Content-Disposition header
    content_disposition = response.headers.get('content-disposition', '')
    if 'filename=' in content_disposition:
        match = re.search(r'filename[*]?=["\']?([^"\';]+)', content_disposition)
        if match:
            filename = match.group(1)
            ext = os.path.splitext(filename)[1].lower()

    # Try to infer extension from content-type if not in URL
    content_type = response.headers.get('content-type', '').split(';')[0].strip()
    if not ext:
        type_to_ext = {
            'application/pdf': '.pdf',
            'application/vnd.openxmlformats-officedocument.wordprocessingml.document': '.docx',
            'application/vnd.openxmlformats-officedocument.presentationml.presentation': '.pptx',
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': '.xlsx',
            'text/html': '.html',
            'text/markdown': '.md',
            'text/csv': '.csv',
            'text/plain': '.txt',
            'image/png': '.png',
            'image/jpeg': '.jpg',
            'image/gif': '.gif',
            'image/webp': '.webp',
            'application/xml': '.xml',
            'text/xml': '.xml',
        }
        ext = type_to_ext.get(content_type, '')
        if ext and not filename.endswith(ext):
            filename = filename + ext

    # Validate extension
    if ext.lower() not in ALLOWED_EXTENSIONS:
        raise BadRequest(f"File type '{ext}' not allowed. Allowed types: {', '.join(sorted(ALLOWED_EXTENSIONS))}")

    # Download content
    downloaded_size = 0
    chunks = []

    for chunk in response.iter_content(chunk_size=8192):
        downloaded_size += len(chunk)
        if downloaded_size > MAX_URL_DOWNLOAD_SIZE:
            raise BadRequest(f"File too large. Maximum size: {MAX_URL_DOWNLOAD_SIZE // (1024*1024)}MB")
        chunks.append(chunk)

    content = b''.join(chunks)
    extracted_images = []

    # For HTML content, extract and embed images
    is_html = ext.lower() in ('.html', '.htm') or content_type == 'text/html'
    if is_html and job_id:
        print(f"[download_from_url] Processing HTML content, extracting images...")
        content, extracted_images = extract_and_download_images_from_html(content, url, job_id)
        print(f"[download_from_url] Extracted {len(extracted_images)} images")

    # Save using file_manager
    saved_path, safe_filename, file_size = file_manager.save_upload_from_bytes(
        content, filename
    )

    return saved_path, filename, file_size, extracted_images


@convert_bp.route("/convert", methods=["POST"])
@limiter.limit(convert_limit)
def upload_and_convert():
    """
    Upload a document and start conversion.

    Expects multipart/form-data with:
    - file: The document file
    - settings (optional): JSON string of conversion settings

    Returns:
        JSON with job_id and initial status
    """
    # Check if file is present
    if "file" not in request.files:
        raise BadRequest("No file provided")

    file = request.files["file"]
    if file.filename == "":
        raise BadRequest("No file selected")

    # Validate file type
    if not file_manager.allowed_file(file.filename):
        raise BadRequest(f"File type not allowed. Allowed types: {', '.join(file_manager.upload_folder.parent.name)}")

    # Load saved user settings as the base (not defaults)
    settings = merge_settings(load_user_settings())

    # Override with any settings provided in the request
    if "settings" in request.form:
        try:
            request_settings = json.loads(request.form["settings"])
            settings = merge_settings({**settings, **request_settings})
        except json.JSONDecodeError:
            pass
    settings = _apply_job_options(settings, request.form)

    print(f"[convert] Using OCR backend: {settings.get('ocr', {}).get('backend', 'unknown')}")

    # Save the uploaded file
    saved_path, safe_filename, file_size = file_manager.save_upload(file)

    # Detect input format
    input_format = converter_service.detect_input_format(file.filename)

    # Create conversion job
    job = converter_service.create_job(saved_path, file.filename, settings)

    # Create history entry
    history_service.create_entry(
        job_id=job.id,
        filename=safe_filename,
        original_filename=file.filename,
        input_format=input_format,
        settings=settings,
        file_size=file_size,
        source_type="upload",
    )

    # Define callback to update history when conversion completes
    def on_complete(completed_job):
        status = "completed" if completed_job.status == ConversionStatus.COMPLETED else "failed"
        duration = None
        if completed_job.completed_at and completed_job.created_at:
            duration = (completed_job.completed_at - completed_job.created_at).total_seconds()
        ocr_backend = getattr(completed_job, "ocr_backend_used", None) or (
            completed_job.settings.get("ocr", {}) or {}
        ).get("backend")
        history_service.update_status(
            job_id=completed_job.id,
            status=status,
            confidence=completed_job.confidence,
            error_message=completed_job.error,
            output_path=str(completed_job.output_paths.get("markdown", "")),
            processing_duration_seconds=duration,
            ocr_backend_used=ocr_backend,
            page_count=getattr(completed_job, "page_count", None),
            cpu_usage_avg_during_conversion=getattr(completed_job, "cpu_usage_avg_during_conversion", None),
            performance_device_used=getattr(completed_job, "performance_device_used", None),
            images_classify_enabled=getattr(completed_job, "images_classify_enabled", None),
            content_hash=getattr(completed_job, "content_hash", None),
        )
        # Save document path if available
        document_path = getattr(completed_job, "document_json_path", None)
        if document_path:
            history_service.update_document_path(completed_job.id, document_path)

    # Start async conversion
    converter_service.start_conversion(job, on_complete=on_complete)

    return jsonify({
        "job_id": job.id,
        "filename": file.filename,
        "input_format": input_format,
        "status": "processing",
        "message": "Conversion started"
    }), 202


@convert_bp.route("/convert/url", methods=["POST"])
@limiter.limit(convert_limit)
def convert_from_url():
    """
    Convert a document from a URL.

    Expects JSON with:
    - url: The URL of the document to convert
    - settings (optional): Conversion settings

    Returns:
        JSON with job_id and initial status
    """
    data = request.get_json()

    if not data or "url" not in data:
        raise BadRequest("No URL provided")

    url = data["url"].strip()
    if not url:
        raise BadRequest("Empty URL provided")

    # Load saved user settings as the base
    settings = merge_settings(load_user_settings())

    # Override with any settings provided in the request
    if "settings" in data:
        settings = merge_settings({**settings, **data["settings"]})
    settings = _apply_job_options(settings, data)

    print(f"[convert/url] Converting from URL: {url}")
    print(f"[convert/url] Using OCR backend: {settings.get('ocr', {}).get('backend', 'unknown')}")

    # Generate job ID first so we can use it for image extraction
    job_id = str(uuid.uuid4())

    # Download the file from URL (with image extraction for HTML)
    saved_path, filename, file_size, extracted_images = download_from_url_with_images(url, job_id)

    if extracted_images:
        print(f"[convert/url] Pre-extracted {len(extracted_images)} images from HTML")

    # Detect input format
    input_format = converter_service.detect_input_format(filename)

    # Create conversion job with pre-assigned ID
    job = converter_service.create_job(saved_path, filename, settings, job_id=job_id)

    # Store pre-extracted images in the job
    if extracted_images:
        job.extracted_images = extracted_images

    # Create history entry
    history_service.create_entry(
        job_id=job.id,
        filename=os.path.basename(saved_path),
        original_filename=filename,
        input_format=input_format,
        settings=settings,
        file_size=file_size,
        source_type="url",
    )

    # Define callback to update history when conversion completes
    def on_complete(completed_job):
        status = "completed" if completed_job.status == ConversionStatus.COMPLETED else "failed"
        duration = None
        if completed_job.completed_at and completed_job.created_at:
            duration = (completed_job.completed_at - completed_job.created_at).total_seconds()
        ocr_backend = getattr(completed_job, "ocr_backend_used", None) or (
            completed_job.settings.get("ocr", {}) or {}
        ).get("backend")
        history_service.update_status(
            job_id=completed_job.id,
            status=status,
            confidence=completed_job.confidence,
            error_message=completed_job.error,
            output_path=str(completed_job.output_paths.get("markdown", "")),
            processing_duration_seconds=duration,
            ocr_backend_used=ocr_backend,
            page_count=getattr(completed_job, "page_count", None),
            cpu_usage_avg_during_conversion=getattr(completed_job, "cpu_usage_avg_during_conversion", None),
            performance_device_used=getattr(completed_job, "performance_device_used", None),
            images_classify_enabled=getattr(completed_job, "images_classify_enabled", None),
            content_hash=getattr(completed_job, "content_hash", None),
        )
        # Save document path if available
        document_path = getattr(completed_job, "document_json_path", None)
        if document_path:
            history_service.update_document_path(completed_job.id, document_path)

    # Start async conversion
    converter_service.start_conversion(job, on_complete=on_complete)

    return jsonify({
        "job_id": job.id,
        "filename": filename,
        "source_url": url,
        "input_format": input_format,
        "status": "processing",
        "message": "Conversion started",
        "images_preextracted": len(extracted_images) if extracted_images else 0
    }), 202


@convert_bp.route("/convert/url/batch", methods=["POST"])
@limiter.limit(convert_limit)
def convert_from_urls_batch():
    """
    Convert multiple documents from URLs.

    Expects JSON with:
    - urls: Array of URLs to convert
    - settings (optional): Conversion settings

    Returns:
        JSON with list of job_ids and statuses
    """
    data = request.get_json()

    if not data or "urls" not in data:
        raise BadRequest("No URLs provided")

    urls = data["urls"]
    if not isinstance(urls, list) or not urls:
        raise BadRequest("URLs must be a non-empty array")
    if len(urls) > MAX_BATCH_ITEMS:
        raise BadRequest(f"Too many URLs. Maximum per batch: {MAX_BATCH_ITEMS}")

    # Load saved user settings as the base
    settings = merge_settings(load_user_settings())

    # Override with any settings provided in the request
    if "settings" in data:
        settings = merge_settings({**settings, **data["settings"]})
    settings = _apply_job_options(settings, data)

    print(f"[convert/url/batch] Converting {len(urls)} URLs")
    print(f"[convert/url/batch] Using OCR backend: {settings.get('ocr', {}).get('backend', 'unknown')}")

    jobs = []
    for url in urls:
        url = url.strip() if isinstance(url, str) else ""
        if not url:
            jobs.append({
                "url": url,
                "status": "rejected",
                "error": "Empty URL"
            })
            continue

        try:
            # Generate job ID first so we can use it for image extraction
            job_id = str(uuid.uuid4())

            # Download the file from URL (with image extraction for HTML)
            saved_path, filename, file_size, extracted_images = download_from_url_with_images(url, job_id)

            # Detect input format
            input_format = converter_service.detect_input_format(filename)

            # Create conversion job with pre-assigned ID
            job = converter_service.create_job(saved_path, filename, settings, job_id=job_id)

            # Store pre-extracted images in the job
            if extracted_images:
                job.extracted_images = extracted_images

            # Create history entry
            history_service.create_entry(
                job_id=job.id,
                filename=os.path.basename(saved_path),
                original_filename=filename,
                input_format=input_format,
                settings=settings,
                file_size=file_size,
                source_type="batch",
            )

            # Define callback to update history when conversion completes
            def on_complete(completed_job):
                status = "completed" if completed_job.status == ConversionStatus.COMPLETED else "failed"
                duration = None
                if completed_job.completed_at and completed_job.created_at:
                    duration = (completed_job.completed_at - completed_job.created_at).total_seconds()
                ocr_backend = getattr(completed_job, "ocr_backend_used", None) or (
                    completed_job.settings.get("ocr", {}) or {}
                ).get("backend")
                history_service.update_status(
                    job_id=completed_job.id,
                    status=status,
                    confidence=completed_job.confidence,
                    error_message=completed_job.error,
                    output_path=str(completed_job.output_paths.get("markdown", "")),
                    processing_duration_seconds=duration,
                    ocr_backend_used=ocr_backend,
                    page_count=getattr(completed_job, "page_count", None),
                    content_hash=getattr(completed_job, "content_hash", None),
                )
                # Save document path if available
                document_path = getattr(completed_job, "document_json_path", None)
                if document_path:
                    history_service.update_document_path(completed_job.id, document_path)

            # Start async conversion
            converter_service.start_conversion(job, on_complete=on_complete)

            jobs.append({
                "job_id": job.id,
                "url": url,
                "filename": filename,
                "input_format": input_format,
                "status": "processing",
                "images_preextracted": len(extracted_images) if extracted_images else 0
            })

        except BadRequest as e:
            jobs.append({
                "url": url,
                "status": "rejected",
                "error": str(e.description)
            })
        except Exception as e:
            # Log the full exception with stack trace on the server, but do not expose details to the client
            logger.exception("Unexpected error while processing URL '%s'", url)
            jobs.append({
                "url": url,
                "status": "rejected",
                "error": "Failed to process URL"
            })

    return jsonify({
        "jobs": jobs,
        "total": len(jobs),
        "message": f"Started {len([j for j in jobs if j.get('status') == 'processing'])} conversions"
    }), 202


@convert_bp.route("/convert/batch", methods=["POST"])
@limiter.limit(convert_limit)
def upload_and_convert_batch():
    """
    Upload multiple documents and start batch conversion.

    Expects multipart/form-data with:
    - files: Multiple document files
    - settings (optional): JSON string of conversion settings

    Returns:
        JSON with list of job_ids and statuses
    """
    # Check if files are present
    if "files" not in request.files:
        raise BadRequest("No files provided")

    files = request.files.getlist("files")
    if not files or all(f.filename == "" for f in files):
        raise BadRequest("No files selected")
    if len(files) > MAX_BATCH_ITEMS:
        raise BadRequest(f"Too many files. Maximum per batch: {MAX_BATCH_ITEMS}")

    # Load saved user settings as the base (not defaults)
    settings = merge_settings(load_user_settings())

    # Override with any settings provided in the request
    if "settings" in request.form:
        try:
            request_settings = json.loads(request.form["settings"])
            settings = merge_settings({**settings, **request_settings})
        except json.JSONDecodeError:
            pass
    settings = _apply_job_options(settings, request.form)

    print(f"[convert/batch] Using OCR backend: {settings.get('ocr', {}).get('backend', 'unknown')}")

    jobs = []
    for file in files:
        if file.filename == "":
            continue

        # Validate file type
        if not file_manager.allowed_file(file.filename):
            jobs.append({
                "filename": file.filename,
                "status": "rejected",
                "error": "File type not allowed"
            })
            continue

        # Save the uploaded file
        saved_path, safe_filename, file_size = file_manager.save_upload(file)

        # Detect input format
        input_format = converter_service.detect_input_format(file.filename)

        # Create conversion job
        job = converter_service.create_job(saved_path, file.filename, settings)

        # Create history entry
        history_service.create_entry(
            job_id=job.id,
            filename=safe_filename,
            original_filename=file.filename,
            input_format=input_format,
            settings=settings,
            file_size=file_size,
            source_type="batch",
        )

        # Define callback to update history when conversion completes
        def on_complete(completed_job):
            status = "completed" if completed_job.status == ConversionStatus.COMPLETED else "failed"
            duration = None
            if completed_job.completed_at and completed_job.created_at:
                duration = (completed_job.completed_at - completed_job.created_at).total_seconds()
            ocr_backend = getattr(completed_job, "ocr_backend_used", None) or (
                completed_job.settings.get("ocr", {}) or {}
            ).get("backend")
            history_service.update_status(
                job_id=completed_job.id,
                status=status,
                confidence=completed_job.confidence,
                error_message=completed_job.error,
                output_path=str(completed_job.output_paths.get("markdown", "")),
                processing_duration_seconds=duration,
                ocr_backend_used=ocr_backend,
                page_count=getattr(completed_job, "page_count", None),
                content_hash=getattr(completed_job, "content_hash", None),
            )
            # Save document path if available
            document_path = getattr(completed_job, "document_json_path", None)
            if document_path:
                history_service.update_document_path(completed_job.id, document_path)

        # Start async conversion
        converter_service.start_conversion(job, on_complete=on_complete)

        jobs.append({
            "job_id": job.id,
            "filename": file.filename,
            "input_format": input_format,
            "status": "processing"
        })

    processing_jobs = [j for j in jobs if j.get("status") == "processing"]
    if not processing_jobs:
        if not jobs:
            raise BadRequest("No valid files to convert")
        return jsonify({
            "error": "No supported files to convert",
            "jobs": jobs,
            "total": len(jobs),
        }), 400

    return jsonify({
        "jobs": jobs,
        "total": len(jobs),
        "message": f"Started {len(processing_jobs)} conversions"
    }), 202


@convert_bp.route("/convert/batch/connectors", methods=["POST"])
@limiter.limit(convert_limit)
def convert_with_connectors():
    """Accept connector-based batch requests (jobkit integration point)."""
    if not request.is_json:
        raise BadRequest("Content-Type must be application/json")
    data = request.get_json() or {}
    sources = data.get("sources")
    target = data.get("target")
    if not isinstance(sources, list) or not sources:
        raise BadRequest("sources must be a non-empty array")
    if not isinstance(target, dict) or not target.get("kind"):
        raise BadRequest("target.kind is required")

    return jsonify({
        "status": "accepted",
        "message": "Connector batch request accepted",
        "sources_count": len(sources),
        "target_kind": target.get("kind"),
        "note": "Connector execution requires RQ/Ray worker integration.",
    }), 202



# Messages for jobs known only from history (not in this process's memory).
_HISTORY_STATUS_MESSAGES = {
    "completed": "Conversion completed",
    "pending": "Conversion queued",
    "processing": "Conversion in progress",
}

@convert_bp.route("/convert/<job_id>/status", methods=["GET"])
@limiter.exempt
def get_conversion_status(job_id: str):
    """
    Get the status of a conversion job.

    Args:
        job_id: The job identifier

    Returns:
        JSON with current status and progress
    """
    validate_job_id(job_id)
    job = converter_service.get_job(job_id)

    if not job:
        # Check history for completed jobs
        history_entry = history_service.get_entry(job_id)
        if history_entry:
            return jsonify({
                "job_id": job_id,
                "status": history_entry["status"],
                "progress": 100 if history_entry["status"] == "completed" else 0,
                "message": _HISTORY_STATUS_MESSAGES.get(history_entry["status"], "Conversion failed"),
                "confidence": history_entry.get("confidence"),
                "error": history_entry.get("error_message")
            })
        raise NotFound(f"Job {job_id} not found")

    response = {
        "job_id": job.id,
        "status": job.status.value,
        "progress": job.progress,
        "message": job.message
    }

    if job.status == ConversionStatus.COMPLETED:
        response["confidence"] = job.confidence
        response["formats_available"] = list(job.output_paths.keys())
        response["images_count"] = len(job.extracted_images)
        response["tables_count"] = len(job.extracted_tables)
        response["chunks_count"] = len(job.chunks)
        response["ocr_backend_used"] = getattr(job, "ocr_backend_used", None)
        response["effective_pdf_backend"] = getattr(job, "effective_pdf_backend", None)
        response["effective_renderer"] = getattr(job, "effective_renderer", None)
        if job.result:
            response["preview"] = job.result.get("markdown_preview", "")[:1000]
            response["page_count"] = job.result.get("page_count")
            response["warnings"] = job.result.get("warnings") or []

    if job.status == ConversionStatus.FAILED:
        response["error"] = job.error
        warnings = getattr(job, "conversion_warnings", None) or []
        if warnings:
            response["warnings"] = warnings

    return jsonify(response)


@convert_bp.route("/convert/<job_id>/result", methods=["GET"])
def get_conversion_result(job_id: str):
    """
    Get the full result of a completed conversion.

    Args:
        job_id: The job identifier

    Returns:
        JSON with conversion result and preview
    """
    validate_job_id(job_id)
    job = converter_service.get_job(job_id)

    if job:
        if job.status != ConversionStatus.COMPLETED:
            return jsonify({
                "job_id": job_id,
                "status": job.status.value,
                "message": "Conversion not yet completed"
            }), 202

        return jsonify({
            "job_id": job.id,
            "status": "completed",
            "confidence": job.confidence,
            "formats_available": list(job.output_paths.keys()),
            "result": job.result,
            "images_count": len(job.extracted_images),
            "tables_count": len(job.extracted_tables),
            "chunks_count": len(job.chunks),
            "completed_at": job.completed_at.isoformat() if job.completed_at else None
        })

    # Fallback: Check history and output directory (for multi-worker scenarios)
    history_entry = history_service.get_entry(job_id)
    if history_entry and history_entry.get("status") == "completed":
        output_dir = get_validated_output_dir(job_id, OUTPUT_FOLDER)

        # Determine available formats from files on disk
        formats_available = []
        format_extensions = {
            "markdown": ".md",
            "html": ".html",
            "html_split_page": ".split.html",
            "json": ".json",
            "yaml": ".yaml",
            "text": ".txt",
            "doctags": ".doctags",
            "doclang": ".dclg.xml",
            "dclx": ".dclx",
            "vtt": ".vtt",
            "document_tokens": ".tokens.json",
            "chunks": ".chunks.json",
        }
        for fmt, ext in format_extensions.items():
            if list(output_dir.glob(f"*{ext}")):
                formats_available.append(fmt)

        # Count images and tables
        images_dir = output_dir / "images"
        tables_dir = output_dir / "tables"

        # Count all image types, not just PNG
        images_count = 0
        if images_dir.exists():
            image_extensions = ['*.png', '*.jpg', '*.jpeg', '*.gif', '*.webp', '*.svg', '*.bmp']
            for ext in image_extensions:
                images_count += len(list(images_dir.glob(ext)))

        tables_count = len(list(tables_dir.glob("*.csv"))) if tables_dir.exists() else 0

        # Try to read markdown preview
        md_preview = ""
        md_files = list(output_dir.glob("*.md"))
        if md_files:
            try:
                with open(md_files[0], 'r', encoding='utf-8') as f:
                    content = f.read()
                    md_preview = content[:5000] if len(content) > 5000 else content
            except Exception:
                pass

        return jsonify({
            "job_id": job_id,
            "status": "completed",
            "confidence": history_entry.get("confidence"),
            "formats_available": formats_available,
            "result": {
                "markdown_preview": md_preview,
                "formats_available": formats_available,
                "images_count": images_count,
                "tables_count": tables_count,
                "chunks_count": 0
            },
            "images_count": images_count,
            "tables_count": tables_count,
            "chunks_count": 0,
            "completed_at": history_entry.get("completed_at")
        })

    raise NotFound(f"Job {job_id} not found")


@convert_bp.route("/convert/<job_id>/images", methods=["GET"])
def get_extracted_images(job_id: str):
    """
    Get list of extracted images from a conversion.

    Args:
        job_id: The job identifier

    Returns:
        JSON with list of extracted images
    """
    validate_job_id(job_id)
    job = converter_service.get_job(job_id)

    if job:
        if job.status != ConversionStatus.COMPLETED:
            return jsonify({
                "job_id": job_id,
                "status": job.status.value,
                "message": "Conversion not yet completed"
            }), 202

        return jsonify({
            "job_id": job_id,
            "images": job.extracted_images,
            "count": len(job.extracted_images)
        })

    # Fallback: Check if images exist on disk (for multi-worker scenarios)
    output_dir = get_validated_output_dir(job_id, OUTPUT_FOLDER)
    images_dir = output_dir / "images"
    if images_dir.exists():
        images = []
        # Look for all common image formats
        image_extensions = ['*.png', '*.jpg', '*.jpeg', '*.gif', '*.webp', '*.svg', '*.bmp']
        all_image_files = []
        for ext in image_extensions:
            all_image_files.extend(images_dir.glob(ext))

        # Sort by filename to maintain consistent order
        for i, img_path in enumerate(sorted(all_image_files, key=lambda p: p.name)):
            images.append({
                "id": i + 1,
                "filename": img_path.name,
                "path": str(img_path),
                "caption": "",
                "label": None
            })

        if images:
            return jsonify({
                "job_id": job_id,
                "images": images,
                "count": len(images)
            })

    # Check if job exists in history
    history_entry = history_service.get_entry(job_id)
    if history_entry:
        # Job completed but no images extracted
        return jsonify({
            "job_id": job_id,
            "images": [],
            "count": 0
        })

    raise NotFound(f"Job {job_id} not found")


def get_mimetype_for_image(filename: str) -> str:
    """Get the correct MIME type for an image file based on extension."""
    ext = os.path.splitext(filename)[1].lower()
    mimetypes = {
        '.png': 'image/png',
        '.jpg': 'image/jpeg',
        '.jpeg': 'image/jpeg',
        '.gif': 'image/gif',
        '.webp': 'image/webp',
        '.svg': 'image/svg+xml',
        '.bmp': 'image/bmp',
        '.ico': 'image/x-icon',
    }
    return mimetypes.get(ext, 'application/octet-stream')


@convert_bp.route("/convert/<job_id>/images/<int:image_id>", methods=["GET"])
def download_extracted_image(job_id: str, image_id: int):
    """
    Download a specific extracted image.

    Args:
        job_id: The job identifier
        image_id: The image identifier (1-based)

    Returns:
        Image file
    """
    validate_job_id(job_id)
    job = converter_service.get_job(job_id)

    if job:
        if job.status != ConversionStatus.COMPLETED:
            return jsonify({"error": "Conversion not completed"}), 400

        # Find the image
        image = next((img for img in job.extracted_images if img["id"] == image_id), None)
        if not image:
            raise NotFound(f"Image {image_id} not found")

        image_path = image.get("path")
        if not image_path or not os.path.exists(image_path):
            raise NotFound("Image file not found")

        # Security: Validate path is within OUTPUT_FOLDER to prevent path traversal
        image_path_obj = Path(image_path).resolve()
        output_folder_resolved = OUTPUT_FOLDER.resolve()
        try:
            image_path_obj.relative_to(output_folder_resolved)
        except ValueError:
            raise NotFound("Image file not found")

        filename = image.get("filename", f"image_{image_id}.png")
        mimetype = get_mimetype_for_image(filename)

        return send_file(
            str(image_path_obj),
            mimetype=mimetype,
            as_attachment=True,
            download_name=filename
        )

    # Fallback: Look for image on disk (for multi-worker scenarios)
    output_dir = get_validated_output_dir(job_id, OUTPUT_FOLDER)
    images_dir = output_dir / "images"
    if images_dir.exists():
        # Find all image files with common extensions
        image_extensions = ['*.png', '*.jpg', '*.jpeg', '*.gif', '*.webp', '*.svg', '*.bmp']
        all_image_files = []
        for ext in image_extensions:
            all_image_files.extend(images_dir.glob(ext))

        # Sort by filename to maintain consistent order
        image_files = sorted(all_image_files, key=lambda p: p.name)

        if 0 < image_id <= len(image_files):
            image_path = image_files[image_id - 1]
            # Security: Validate path is within OUTPUT_FOLDER (already validated by glob, but double-check)
            image_path_resolved = image_path.resolve()
            output_folder_resolved = OUTPUT_FOLDER.resolve()
            try:
                image_path_resolved.relative_to(output_folder_resolved)
            except ValueError:
                raise NotFound("Image file not found")

            mimetype = get_mimetype_for_image(image_path.name)
            return send_file(
                str(image_path_resolved),
                mimetype=mimetype,
                as_attachment=True,
                download_name=image_path.name
            )
        raise NotFound(f"Image {image_id} not found")

    raise NotFound(f"Job {job_id} not found")


@convert_bp.route("/convert/<job_id>/tables", methods=["GET"])
def get_extracted_tables(job_id: str):
    """
    Get list of extracted tables from a conversion.

    Args:
        job_id: The job identifier

    Returns:
        JSON with list of extracted tables
    """
    validate_job_id(job_id)
    job = converter_service.get_job(job_id)

    if job:
        if job.status != ConversionStatus.COMPLETED:
            return jsonify({
                "job_id": job_id,
                "status": job.status.value,
                "message": "Conversion not yet completed"
            }), 202

        return jsonify({
            "job_id": job_id,
            "tables": job.extracted_tables,
            "count": len(job.extracted_tables)
        })

    # Fallback: Check if tables exist on disk (for multi-worker scenarios)
    output_dir = get_validated_output_dir(job_id, OUTPUT_FOLDER)
    tables_dir = output_dir / "tables"
    if tables_dir.exists():
        tables = []
        for i, csv_path in enumerate(sorted(tables_dir.glob("*.csv"))):
            table_data = {
                "id": i + 1,
                "label": None,
                "caption": "",
                "rows": [],
                "csv_path": str(csv_path),
            }
            # Try to read CSV content
            try:
                import csv
                with open(csv_path, 'r', newline='', encoding='utf-8') as f:
                    reader = csv.reader(f)
                    table_data["rows"] = list(reader)
            except Exception:
                pass

            # Check for corresponding image
            img_path = tables_dir / f"table_{i+1}.png"
            if img_path.exists():
                table_data["image_path"] = str(img_path)

            tables.append(table_data)

        return jsonify({
            "job_id": job_id,
            "tables": tables,
            "count": len(tables)
        })

    # Check if job exists in history
    history_entry = history_service.get_entry(job_id)
    if history_entry:
        # Job completed but no tables extracted
        return jsonify({
            "job_id": job_id,
            "tables": [],
            "count": 0
        })

    raise NotFound(f"Job {job_id} not found")


@convert_bp.route("/convert/<job_id>/tables/<int:table_id>/csv", methods=["GET"])
def download_table_csv(job_id: str, table_id: int):
    """
    Download a specific table as CSV.

    Args:
        job_id: The job identifier
        table_id: The table identifier (1-based)

    Returns:
        CSV file
    """
    validate_job_id(job_id)
    job = converter_service.get_job(job_id)

    if not job:
        raise NotFound(f"Job {job_id} not found")

    if job.status != ConversionStatus.COMPLETED:
        return jsonify({"error": "Conversion not completed"}), 400

    # Find the table
    table = next((t for t in job.extracted_tables if t["id"] == table_id), None)
    if not table:
        raise NotFound(f"Table {table_id} not found")

    csv_path = table.get("csv_path")
    if not csv_path or not os.path.exists(csv_path):
        raise NotFound("CSV file not found")

    # Security: Validate path is within OUTPUT_FOLDER to prevent path traversal
    csv_path_obj = Path(csv_path).resolve()
    output_folder_resolved = OUTPUT_FOLDER.resolve()
    try:
        csv_path_obj.relative_to(output_folder_resolved)
    except ValueError:
        raise NotFound("CSV file not found")

    return send_file(
        str(csv_path_obj),
        mimetype="text/csv",
        as_attachment=True,
        download_name=f"table_{table_id}.csv"
    )


@convert_bp.route("/convert/<job_id>/tables/<int:table_id>/image", methods=["GET"])
def download_table_image(job_id: str, table_id: int):
    """
    Download a specific table as image.

    Args:
        job_id: The job identifier
        table_id: The table identifier (1-based)

    Returns:
        Image file
    """
    validate_job_id(job_id)
    job = converter_service.get_job(job_id)

    if not job:
        raise NotFound(f"Job {job_id} not found")

    if job.status != ConversionStatus.COMPLETED:
        return jsonify({"error": "Conversion not completed"}), 400

    # Find the table
    table = next((t for t in job.extracted_tables if t["id"] == table_id), None)
    if not table:
        raise NotFound(f"Table {table_id} not found")

    image_path = table.get("image_path")
    if not image_path or not os.path.exists(image_path):
        raise NotFound("Table image not found")

    # Security: Validate path is within OUTPUT_FOLDER to prevent path traversal
    image_path_obj = Path(image_path).resolve()
    output_folder_resolved = OUTPUT_FOLDER.resolve()
    try:
        image_path_obj.relative_to(output_folder_resolved)
    except ValueError:
        raise NotFound("Table image not found")

    return send_file(
        str(image_path_obj),
        mimetype="image/png",
        as_attachment=True,
        download_name=f"table_{table_id}.png"
    )


@convert_bp.route("/convert/<job_id>/chunks", methods=["GET"])
def get_document_chunks(job_id: str):
    """
    Get document chunks for RAG applications.

    Args:
        job_id: The job identifier

    Returns:
        JSON with list of document chunks
    """
    validate_job_id(job_id)
    job = converter_service.get_job(job_id)

    if not job:
        raise NotFound(f"Job {job_id} not found")

    if job.status != ConversionStatus.COMPLETED:
        return jsonify({
            "job_id": job_id,
            "status": job.status.value,
            "message": "Conversion not yet completed"
        }), 202

    return jsonify({
        "job_id": job_id,
        "chunks": job.chunks,
        "count": len(job.chunks)
    })


@convert_bp.route("/export/<job_id>/<format_type>", methods=["GET"])
def export_document(job_id: str, format_type: str):
    validate_job_id(job_id)
    """
    Download the converted document in a specific format.

    Args:
        job_id: The job identifier
        format_type: Output format (markdown, html, json, doctags, doclang, text, document_tokens, chunks)

    Returns:
        File download
    """
    valid_formats = ["markdown", "html", "html_split_page", "json", "yaml", "doctags", "doclang", "dclx", "vtt", "text", "document_tokens", "chunks"]
    if format_type not in valid_formats:
        raise BadRequest(f"Invalid format. Valid formats: {', '.join(valid_formats)}")

    job = converter_service.get_job(job_id)

    if not job:
        raise NotFound(f"Job {job_id} not found")

    if job.status != ConversionStatus.COMPLETED:
        return jsonify({
            "error": "Conversion not completed",
            "status": job.status.value
        }), 400

    output_path = converter_service.get_output_path(job_id, format_type)

    if not output_path:
        raise NotFound(f"Output format '{format_type}' not available for this job")

    # Security: Validate path is within OUTPUT_FOLDER to prevent path traversal
    output_path_obj = Path(output_path).resolve()
    output_folder_resolved = OUTPUT_FOLDER.resolve()
    try:
        output_path_obj.relative_to(output_folder_resolved)
    except ValueError:
        raise NotFound(f"Output format '{format_type}' not available for this job")

    # Determine MIME type
    mime_types = {
        "markdown": "text/markdown",
        "html": "text/html",
        "json": "application/json",
        "doctags": "text/plain",
        "doclang": "application/xml",
        "dclx": "application/octet-stream",
        "yaml": "application/yaml",
        "html_split_page": "text/html",
        "vtt": "text/vtt",
        "text": "text/plain",
        "document_tokens": "application/json",
        "chunks": "application/json"
    }

    return send_file(
        str(output_path_obj),
        mimetype=mime_types.get(format_type, "text/plain"),
        as_attachment=True,
        download_name=output_path_obj.name
    )


@convert_bp.route("/export/<job_id>/<format_type>/content", methods=["GET"])
def get_export_content(job_id: str, format_type: str):
    validate_job_id(job_id)
    """
    Get the converted content as JSON (for preview).

    Args:
        job_id: The job identifier
        format_type: Output format

    Returns:
        JSON with content
    """
    valid_formats = ["markdown", "html", "html_split_page", "json", "yaml", "doctags", "doclang", "dclx", "vtt", "text", "document_tokens", "chunks"]
    if format_type not in valid_formats:
        raise BadRequest(f"Invalid format. Valid formats: {', '.join(valid_formats)}")

    content = converter_service.get_output_content(job_id, format_type)

    if content is None:
        raise NotFound(f"Content not available")

    return jsonify({
        "job_id": job_id,
        "format": format_type,
        "content": content
    })


@convert_bp.route("/convert/<job_id>", methods=["DELETE"])
def cancel_or_delete_job(job_id: str):
    validate_job_id(job_id)
    """
    Cancel a running job or delete a completed job.

    Args:
        job_id: The job identifier

    Returns:
        JSON confirmation
    """
    job = converter_service.get_job(job_id)

    if job:
        converter_service.cleanup_job(job_id)

    # Also delete from history
    history_service.delete_entry(job_id)

    return jsonify({
        "message": f"Job {job_id} deleted",
        "job_id": job_id
    })

