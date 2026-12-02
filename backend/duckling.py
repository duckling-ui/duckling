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

"""Flask application entry point for Duckling."""

import os
import sys
import subprocess
import logging
import shutil
import re
import html as html_lib
import hmac
from urllib.parse import urlparse
from pathlib import Path
from flask import Flask, jsonify, send_from_directory, abort, request
from flask_cors import CORS
from werkzeug.middleware.proxy_fix import ProxyFix

from config import get_config
from logging_config import configure_logging
from models.database import init_db
from routes import convert_bp, settings_bp, history_bp
from rate_limit import heavy_limit, init_rate_limiting, limiter

logger = logging.getLogger(__name__)
configure_logging()

# Docs directories - handle both Docker and local environments
BACKEND_DIR = Path(__file__).parent.absolute()

# In Docker, files are at /app/; locally, they're at parent of backend
if BACKEND_DIR == Path("/app"):
    # Running in Docker
    PROJECT_ROOT = BACKEND_DIR
    DOCS_DIR = BACKEND_DIR / "docs"
    SITE_DIR = BACKEND_DIR / "site"
else:
    # Running locally
    PROJECT_ROOT = BACKEND_DIR.parent
    DOCS_DIR = PROJECT_ROOT / "docs"
    SITE_DIR = PROJECT_ROOT / "site"


def build_docs():
    """Build the MkDocs documentation site."""
    if not DOCS_DIR.exists():
        logger.warning(f"Docs directory not found at {DOCS_DIR}, skipping docs build")
        print(f"Docs directory not found, skipping docs build")
        return False

    mkdocs_yml = PROJECT_ROOT / "mkdocs.yml"
    if not mkdocs_yml.exists():
        logger.warning(f"mkdocs.yml not found at {mkdocs_yml}, skipping docs build")
        print(f"mkdocs.yml not found, skipping docs build")
        return False

    try:
        # Update version in mkdocs.yml before building
        version_script = PROJECT_ROOT / "scripts" / "get_version.py"
        if version_script.exists():
            # Prefer repo-local venv if present, otherwise fall back to PATH.
            venv_python = PROJECT_ROOT / "venv" / "bin" / "python"
            python_exe = str(venv_python) if venv_python.exists() else (shutil.which("python3") or shutil.which("python"))
            if python_exe:
                try:
                    logger.info("Updating version in mkdocs.yml...")
                    subprocess.run(
                        [python_exe, str(version_script)],
                        cwd=PROJECT_ROOT,
                        capture_output=True,
                        text=True,
                        timeout=30,
                        check=False  # Don't fail if version update fails
                    )
                except Exception as e:
                    logger.warning(f"Could not update version: {e}")

        logger.info("Building documentation with MkDocs...")
        # Try environments in order: backend's Python (has docs deps when running locally),
        # repo venv, then PATH.
        venv_python = PROJECT_ROOT / "venv" / "bin" / "python"
        venv_mkdocs = PROJECT_ROOT / "venv" / "bin" / "mkdocs"
        path_mkdocs = shutil.which("mkdocs")

        mkdocs_candidates: list[list[str]] = []
        # First: use the same Python as the backend (works when docs deps are in backend venv)
        mkdocs_candidates.append([sys.executable, "-m", "mkdocs"])
        if venv_python.exists():
            mkdocs_candidates.append([str(venv_python), "-m", "mkdocs"])
        if venv_mkdocs.exists():
            mkdocs_candidates.append([str(venv_mkdocs)])
        if path_mkdocs:
            mkdocs_candidates.append([path_mkdocs])
        mkdocs_candidates.append(["mkdocs"])

        last_result = None
        for cmd in mkdocs_candidates:
            try:
                result = subprocess.run(
                    [*cmd, "build", "--strict"],
                    cwd=PROJECT_ROOT,
                    capture_output=True,
                    text=True,
                    timeout=120  # 2 minute timeout
                )
                last_result = result
            except FileNotFoundError:
                continue

            if result.returncode == 0:
                break

            # If this environment is missing plugins or modules, try the next candidate.
            combined = (result.stdout or "") + "\n" + (result.stderr or "")
            if 'The "i18n" plugin is not installed' in combined or "cannot find module" in combined:
                logger.warning(
                    "MkDocs is missing required dependencies in this environment. "
                    "If you're running locally, install docs deps: pip install -r backend/requirements.txt"
                )
                continue

        if last_result is None:
            raise FileNotFoundError("mkdocs not found")

        if last_result.returncode == 0:
            logger.info("Documentation built successfully")
            site_dir = PROJECT_ROOT / "site"
            # Copy sitemap.xml to each language directory for SEO crawlers
            # Note: English (default locale) is at site root, not site/en/
            sitemap_xml = site_dir / "sitemap.xml"
            if sitemap_xml.exists():
                try:
                    # Copy to non-default language directories (es, fr, de)
                    for lang in ["es", "fr", "de"]:
                        lang_dir = site_dir / lang
                        if lang_dir.exists():
                            lang_sitemap = lang_dir / "sitemap.xml"
                            shutil.copy2(sitemap_xml, lang_sitemap)
                            logger.info(f"Copied sitemap.xml to {lang}/ directory")
                    # For English, ensure sitemap.xml is accessible at /en/sitemap.xml
                    # Create site/en/ directory if it doesn't exist (for compatibility)
                    en_dir = site_dir / "en"
                    en_dir.mkdir(exist_ok=True)
                    en_sitemap = en_dir / "sitemap.xml"
                    shutil.copy2(sitemap_xml, en_sitemap)
                    logger.info("Copied sitemap.xml to en/ directory (for /en/sitemap.xml requests)")
                except Exception as e:
                    logger.warning(f"Could not copy sitemap.xml to language directories: {e}")

            return True
        else:
            logger.error(f"MkDocs build failed: {last_result.stderr}")
            return False
    except FileNotFoundError:
        logger.warning(
            "MkDocs tooling not installed. Install backend deps: pip install -r requirements.txt (from the backend directory)"
        )
        return False
    except subprocess.TimeoutExpired:
        logger.error("MkDocs build timed out")
        return False
    except Exception as e:
        logger.error(f"Error building docs: {e}")
        return False


def create_app(config_class=None):
    """Application factory for creating Flask app."""

    app = Flask("duckling")

    # Load configuration
    if config_class is None:
        config_class = get_config()
    app.config.from_object(config_class)

    # Behind a reverse proxy the peer address is the proxy; take the client
    # address from X-Forwarded-For, but only from the configured number of
    # trusted hops so clients cannot spoof it to dodge rate limits.
    trusted_proxies = app.config.get("TRUSTED_PROXIES", 0)
    if trusted_proxies:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=trusted_proxies)

    init_rate_limiting(app)

    # Enable CORS for frontend communication
    CORS(app, resources={
        r"/api/*": {
            "origins": getattr(config_class, "CORS_ORIGINS", ["http://localhost:3000", "http://localhost:5173", "http://127.0.0.1:3000", "http://127.0.0.1:5173"]),
            "methods": ["GET", "POST", "PUT", "DELETE", "OPTIONS"],
            "allow_headers": ["Content-Type", "Authorization", "X-Api-Key"]
        }
    })

    @app.before_request
    def block_cross_site_writes():
        """
        Reject state-changing API requests sent by other websites.

        Browsers attach an Origin header to cross-site POST/PUT/DELETE requests.
        Without this check any page the user visits could drive a local,
        unauthenticated Duckling instance (uploads, deletes, package installs).
        Non-browser clients (curl, scripts) send no Origin and are unaffected.
        """
        if request.method not in ("POST", "PUT", "PATCH", "DELETE"):
            return None
        if not (request.path or "").startswith("/api/"):
            return None
        origin = request.headers.get("Origin")
        if not origin:
            return None
        allowed = app.config.get("CORS_ORIGINS") or []
        if isinstance(allowed, str):
            allowed = [allowed]
        if "*" in allowed or origin in allowed:
            return None
        # Same-site: the page was served from the host the request is sent to
        # (e.g. the bundled nginx frontend proxying /api).
        origin_host = (urlparse(origin).hostname or "").lower()
        request_host = (request.host or "").rsplit(":", 1)[0].strip("[]").lower()
        if origin_host and origin_host == request_host:
            return None
        return jsonify({"error": "Forbidden", "message": "Cross-origin request not allowed"}), 403

    @app.before_request
    def require_api_key():
        api_key = app.config.get("API_KEY", "")
        if not api_key:
            return None
        path = request.path or ""
        if path == "/api/health" or path.startswith("/api/docs/site"):
            return None
        if path.startswith("/api/"):
            provided = request.headers.get("X-Api-Key", "")
            if not hmac.compare_digest(provided.encode("utf-8"), str(api_key).encode("utf-8")):
                return jsonify({"error": "Unauthorized", "message": "Invalid API key"}), 401
        return None

    # Initialize database
    with app.app_context():
        init_db()
        # Migrate legacy settings if they exist
        from routes.settings import migrate_legacy_settings
        migrate_legacy_settings()
        # Reconcile history: add any on-disk conversions missing from DB
        from services.history import history_service
        try:
            added_count, _ = history_service.reconcile_from_disk()
            if added_count > 0:
                logger.info(f"Reconciled {added_count} history entries from disk")
        except Exception as e:
            logger.warning(f"History reconciliation failed: {e}")

    # Register blueprints
    app.register_blueprint(convert_bp, url_prefix="/api")
    app.register_blueprint(settings_bp, url_prefix="/api")
    app.register_blueprint(history_bp, url_prefix="/api")

    # Health check endpoint
    @app.route("/api/health")
    @limiter.exempt
    def health_check():
        """Health check endpoint."""
        return jsonify({
            "status": "healthy",
            "service": "duckling-backend"
        })

    # Supported formats endpoint
    @app.route("/api/formats")
    def get_formats():
        """Get supported input and output formats."""
        return jsonify({
            "input_formats": [
                {"id": "pdf", "name": "PDF", "extensions": [".pdf"]},
                {"id": "docx", "name": "Word Document", "extensions": [".docx"]},
                {"id": "pptx", "name": "PowerPoint", "extensions": [".pptx"]},
                {"id": "xlsx", "name": "Excel", "extensions": [".xlsx"]},
                {"id": "html", "name": "HTML", "extensions": [".html", ".htm"]},
                {"id": "md", "name": "Markdown", "extensions": [".md", ".markdown", ".MD"]},
                {"id": "csv", "name": "CSV", "extensions": [".csv"]},
                {"id": "image", "name": "Image", "extensions": [".png", ".jpg", ".jpeg", ".tiff", ".tif", ".gif", ".webp", ".bmp"]},
                {"id": "audio", "name": "Audio", "extensions": [".wav", ".mp3"]},
                {"id": "video", "name": "Video", "extensions": [".mp4", ".mov", ".mkv"]},
                {"id": "vtt", "name": "WebVTT", "extensions": [".vtt"]},
                {"id": "xml", "name": "XML", "extensions": [".xml"]},
                {"id": "asciidoc", "name": "AsciiDoc", "extensions": [".asciidoc", ".adoc"]},
                {"id": "odt", "name": "OpenDocument Text", "extensions": [".odt"]},
                {"id": "ods", "name": "OpenDocument Spreadsheet", "extensions": [".ods"]},
                {"id": "odp", "name": "OpenDocument Presentation", "extensions": [".odp"]},
                {"id": "epub", "name": "EPUB", "extensions": [".epub"]},
                {"id": "latex", "name": "LaTeX", "extensions": [".tex", ".latex"]},
                {"id": "email", "name": "Email", "extensions": [".eml", ".msg"]},
                {"id": "dclx", "name": "DCLX", "extensions": [".dclx"]}
            ],
            "output_formats": [
                {"id": "markdown", "name": "Markdown", "extension": ".md"},
                {"id": "html", "name": "HTML", "extension": ".html"},
                {"id": "json", "name": "JSON", "extension": ".json"},
                {"id": "doctags", "name": "DocTags", "extension": ".doctags"},
                {"id": "doclang", "name": "DocLang", "extension": ".dclg.xml"},
                {"id": "dclx", "name": "DCLX", "extension": ".dclx"},
                {"id": "yaml", "name": "YAML", "extension": ".yaml"},
                {"id": "html_split_page", "name": "HTML (Split by Page)", "extension": ".html"},
                {"id": "vtt", "name": "WebVTT", "extension": ".vtt"},
                {"id": "text", "name": "Plain Text", "extension": ".txt"}
            ]
        })

    # Documentation endpoints - serve from MkDocs built site
    @app.route("/api/docs")
    def list_docs():
        """List available documentation pages from the MkDocs site."""
        docs = []
        site_exists = SITE_DIR.exists() and (SITE_DIR / "index.html").exists()
        supported_languages = ("en", "es", "fr", "de")
        requested_lang = (request.args.get("lang") or "en").lower()
        if requested_lang not in supported_languages:
            requested_lang = "en"

        section_label_by_lang = {
            "en": {
                "api": "API",
                "architecture": "Architecture",
                "contributing": "Contributing",
                "deployment": "Deployment",
                "getting-started": "Getting Started",
                "user-guide": "User Guide",
            },
            "es": {
                "api": "API",
                "architecture": "Arquitectura",
                "contributing": "Contribuir",
                "deployment": "Despliegue",
                "getting-started": "Primeros pasos",
                "user-guide": "Guía del usuario",
            },
            "fr": {
                "api": "API",
                "architecture": "Architecture",
                "contributing": "Contribuer",
                "deployment": "Déploiement",
                "getting-started": "Bien démarrer",
                "user-guide": "Guide d'utilisation",
            },
            "de": {
                "api": "API",
                "architecture": "Architektur",
                "contributing": "Mitwirken",
                "deployment": "Bereitstellung",
                "getting-started": "Erste Schritte",
                "user-guide": "Benutzerhandbuch",
            },
        }

        # Translations for common page names (by slug)
        page_label_by_lang = {
            "en": {
                "home": "Home",
                "changelog": "Changelog",
                "conversion": "Conversion API",
                "history": "History API",
                "settings": "Settings API",
                "index": "API Reference",
                "components": "Components",
                "diagrams": "Architecture Diagrams",
                "overview": "System Overview",
                "architecture": "Architecture",
                "code-of-conduct": "Code of Conduct",
                "code-style": "Code Style",
                "contributing": "Contributing",
                "development": "Development Setup",
                "testing": "Testing",
                "deployment": "Deployment",
                "production": "Production Deployment",
                "scaling": "Scaling",
                "security": "Security",
                "configuration": "Configuration Guide",
                "features": "Features",
                "formats": "Supported Formats",
                "screenshots": "Screenshots Gallery",
                "user-guide": "User Guide",
                "docker": "Docker Deployment",
                "getting-started": "Getting Started",
                "installation": "Installation",
                "quickstart": "Quick Start",
            },
            "es": {
                "home": "Inicio",
                "changelog": "Registro de cambios",
                "conversion": "Conversión",
                "history": "Historial (API)",
                "settings": "Configuración (API)",
                "index": "Referencia de la API",
                "components": "Componentes",
                "diagrams": "Diagramas",
                "overview": "Resumen del sistema",
                "architecture": "Arquitectura",
                "code-of-conduct": "Código de conducta",
                "code-style": "Estilo de código",
                "contributing": "Contribuir",
                "development": "Configuración de desarrollo",
                "testing": "Pruebas",
                "deployment": "Despliegue",
                "production": "Producción",
                "scaling": "Escalado",
                "security": "Seguridad",
                "configuration": "Configuración",
                "features": "Funciones",
                "formats": "Formatos compatibles",
                "screenshots": "Capturas de pantalla",
                "user-guide": "Guía de usuario",
                "docker": "Docker",
                "getting-started": "Primeros pasos",
                "installation": "Instalación",
                "quickstart": "Quick Start",
            },
            "fr": {
                "home": "Accueil",
                "changelog": "Journal des modifications",
                "conversion": "Conversion",
                "history": "Historique (API)",
                "settings": "Paramètres (API)",
                "index": "Référence API",
                "components": "Composants",
                "diagrams": "Diagrammes",
                "overview": "Vue d'ensemble du système",
                "architecture": "Architecture",
                "code-of-conduct": "Code de conduite",
                "code-style": "Style de code",
                "contributing": "Contribuer",
                "development": "Configuration de développement",
                "testing": "Tests",
                "deployment": "Déploiement",
                "production": "Déploiement en production",
                "scaling": "Mise à l'échelle",
                "security": "Sécurité",
                "configuration": "Guide de configuration",
                "features": "Fonctionnalités",
                "formats": "Formats pris en charge",
                "screenshots": "Galerie de captures d'écran",
                "user-guide": "Guide d'utilisation",
                "docker": "Déploiement Docker",
                "getting-started": "Bien démarrer",
                "installation": "Installation",
                "quickstart": "Démarrage rapide",
            },
            "de": {
                "home": "Startseite",
                "changelog": "Änderungsprotokoll",
                "conversion": "Konvertierung",
                "history": "Verlauf (API)",
                "settings": "Einstellungen (API)",
                "index": "API-Referenz",
                "components": "Komponenten",
                "diagrams": "Architekturdiagramme",
                "overview": "Systemübersicht",
                "architecture": "Architektur",
                "code-of-conduct": "Verhaltenskodex",
                "code-style": "Code-Stil",
                "contributing": "Mitwirken",
                "development": "Entwicklungsumgebung",
                "testing": "Tests",
                "deployment": "Bereitstellung",
                "production": "Produktionsbereitstellung",
                "scaling": "Skalierung",
                "security": "Sicherheit",
                "configuration": "Konfigurationsanleitung",
                "features": "Funktionen",
                "formats": "Unterstützte Formate",
                "screenshots": "Screenshot-Galerie",
                "user-guide": "Benutzerhandbuch",
                "docker": "Docker-Bereitstellung",
                "getting-started": "Erste Schritte",
                "installation": "Installation",
                "quickstart": "Schnellstart",
            },
        }

        section_slugs = set(section_label_by_lang["en"].keys())

        def _derive_slug_title(slug: str) -> str:
            return slug.replace("-", " ").replace("_", " ").title()

        def _translate_section(slug: str) -> str:
            return section_label_by_lang.get(requested_lang, {}).get(slug, _derive_slug_title(slug))

        def _translate_page(slug: str) -> str | None:
            """Translate common page names like 'home', 'changelog'."""
            return page_label_by_lang.get(requested_lang, {}).get(slug.lower())

        _h1_re = re.compile(r"<h1[^>]*>(.*?)</h1>", re.IGNORECASE | re.DOTALL)
        # Also try to match h1 with class attributes and more flexible patterns
        _h1_alt_re = re.compile(r"<h1[^>]*class=[^>]*>(.*?)</h1>", re.IGNORECASE | re.DOTALL)

        def _extract_page_title(html_path: Path) -> str | None:
            try:
                # Read a bounded amount; MkDocs pages can be large but the H1 is near the top.
                # Read first 50KB which should be enough for the header section
                raw = html_path.read_text(encoding="utf-8", errors="ignore")[:50000]
            except Exception:
                return None

            # Try primary regex first
            m = _h1_re.search(raw)
            if not m:
                # Try alternative pattern
                m = _h1_alt_re.search(raw)

            if not m:
                return None

            title_html = m.group(1)
            # Strip tags inside the H1 and unescape entities.
            title = re.sub(r"<[^>]+>", "", title_html)
            title = html_lib.unescape(title).strip()
            # Remove extra whitespace and newlines
            title = re.sub(r"\s+", " ", title)
            return title or None

        # Auto-build docs if site doesn't exist
        if not site_exists:
            logger.info("Documentation site not found, attempting to build...")
            if build_docs():
                site_exists = True

        if site_exists:
            # Determine which directory to scan for docs pages
            # mkdocs-static-i18n builds default locale at SITE_DIR and non-default at SITE_DIR/<locale>
            # Security: Use explicit mapping instead of string concatenation to avoid CodeQL warnings
            site_dir_resolved = SITE_DIR.resolve()

            # Map validated language codes to safe directory paths
            lang_to_dir = {
                "en": SITE_DIR,
                "es": SITE_DIR / "es",
                "fr": SITE_DIR / "fr",
                "de": SITE_DIR / "de",
            }

            # Get base_dir from validated mapping (defaults to "en" if invalid)
            base_dir = lang_to_dir.get(requested_lang, SITE_DIR)

            # Security: Ensure base_dir is within SITE_DIR to prevent path traversal
            base_dir_resolved = base_dir.resolve()
            try:
                base_dir_resolved.relative_to(site_dir_resolved)
            except ValueError:
                # If path traversal detected, fall back to default
                base_dir = SITE_DIR
                base_dir_resolved = site_dir_resolved

            if not base_dir.exists():
                base_dir = SITE_DIR
                base_dir_resolved = site_dir_resolved

            # Find all index.html files in subdirectories (each represents a page)
            # Security: Validate each file path is within base_dir before processing
            for html_file in base_dir.rglob("index.html"):
                # Security: Ensure html_file is within base_dir to prevent path traversal
                try:
                    html_file_resolved = html_file.resolve()
                    html_file_resolved.relative_to(base_dir_resolved)
                except ValueError:
                    # Skip files outside base_dir (shouldn't happen with rglob, but be safe)
                    continue

                rel_path = html_file.parent.relative_to(base_dir)

                # Skip root index and assets
                if str(rel_path) == ".":
                    docs.append({
                        "id": "index",
                        "name": _translate_page("home"),
                        "path": ""
                    })
                    continue

                # Skip MkDocs build artifacts and non-page directories
                rel_str = str(rel_path)
                if "assets" in rel_str or "search" in rel_str or "includes" in rel_str:
                    continue

                # IMPORTANT: When scanning the default locale (site/), mkdocs-static-i18n
                # outputs other locales under site/<locale>/ (e.g., site/es/). Those are
                # *not* documentation pages for the default locale and must be excluded,
                # otherwise the UI navigation gets polluted with "De/Es/Fr" sections.
                parts = rel_path.parts
                if requested_lang == "en" and parts and parts[0] in supported_languages and parts[0] != "en":
                    continue

                # Create doc entry
                doc_id = "_".join(parts)

                # Create readable, localized name:
                # - Use translated section labels for known sections (deployment/getting-started/etc.)
                # - Extract the page title from the HTML (localized if the page content is localized)
                page_title = _extract_page_title(html_file)
                if len(parts) == 1 and parts[0] in section_slugs:
                    category_label = _translate_section(parts[0])
                    # Try translating the slug first, then use page title or category label
                    page_slug = parts[0]
                    item_label = page_title or _translate_page(page_slug) or category_label
                    display_name = f"{category_label}: {item_label}"
                elif len(parts) > 1:
                    category_label = _translate_section(parts[0])
                    # If no H1 found, try translating the page slug, then fall back to slug-based title.
                    page_slug = parts[-1]
                    item_label = page_title or _translate_page(page_slug) or _derive_slug_title(page_slug)
                    display_name = f"{category_label}: {item_label}"
                else:
                    # Top-level single pages like "changelog" stay under "Home" grouping in the UI.
                    # Try to translate common page names first, then fall back to section translation or slug
                    slug = parts[0]
                    display_name = page_title or _translate_page(slug) or _translate_section(slug) or _derive_slug_title(slug)

                docs.append({
                    "id": doc_id,
                    "name": display_name,
                    "path": str(rel_path)
                })

        return jsonify({
            "docs": sorted(docs, key=lambda x: x["name"]),
            "base_url": f"/api/docs/site/{requested_lang}",
            "site_built": site_exists,
            "language": requested_lang,
            "available_languages": ["en", "es", "fr", "de"]
        })

    @app.route("/api/docs/build", methods=["POST"])
    @limiter.limit(heavy_limit)
    def build_docs_endpoint():
        """Manually trigger a documentation build."""
        success = build_docs()
        if success:
            return jsonify({
                "success": True,
                "message": "Documentation built successfully"
            })
        else:
            return jsonify({
                "success": False,
                "message": "Failed to build documentation. Check server logs for details."
            }), 500

    @app.route("/api/docs/site/")
    @app.route("/api/docs/site/<path:path>")
    @limiter.exempt
    def serve_docs_site(path=""):
        """Serve the MkDocs built site."""
        site_exists = SITE_DIR.exists() and (SITE_DIR / "index.html").exists()

        # Try to auto-build if site doesn't exist
        if not site_exists:
            if build_docs():
                site_exists = True

        if not site_exists:
            abort(404, "Documentation site not built. Run 'mkdocs build' or POST to /api/docs/build")

        # Security: Sanitize and validate the path parameter
        # Remove any path traversal attempts and normalize the path
        sanitized_path = path.lstrip("/")

        # Remove any attempts at path traversal (../, ..\, etc.)
        if ".." in sanitized_path or "\\" in sanitized_path:
            abort(403, "Invalid path")

        # Interpret optional locale prefix in the path.
        # We support /api/docs/site/en|es|fr|de/... regardless of on-disk layout.
        requested_lang = None
        trimmed = sanitized_path

        # Validate locale prefix
        supported_languages = ("en", "es", "fr", "de")
        if trimmed == "en" or trimmed.startswith("en/"):
            requested_lang = "en"
            trimmed = trimmed[2:].lstrip("/")  # strip leading 'en'
        elif trimmed == "es" or trimmed.startswith("es/"):
            requested_lang = "es"
            trimmed = trimmed[2:].lstrip("/")  # strip leading 'es'
        elif trimmed == "fr" or trimmed.startswith("fr/"):
            requested_lang = "fr"
            trimmed = trimmed[2:].lstrip("/")  # strip leading 'fr'
        elif trimmed == "de" or trimmed.startswith("de/"):
            requested_lang = "de"
            trimmed = trimmed[2:].lstrip("/")  # strip leading 'de'

        # Additional security: Check for path traversal after locale removal
        if ".." in trimmed or "\\" in trimmed or trimmed.startswith("/"):
            abort(403, "Invalid path")

        base_dir = SITE_DIR if requested_lang in (None, "en") else (SITE_DIR / requested_lang)

        # Ensure base_dir is within SITE_DIR
        try:
            base_dir.resolve().relative_to(SITE_DIR.resolve())
        except ValueError:
            abort(403, "Invalid locale")

        # Ensure base_dir is within SITE_DIR
        try:
            base_dir.resolve().relative_to(SITE_DIR.resolve())
        except ValueError:
            abort(403, "Invalid locale")

        # Default to index.html
        if not trimmed or trimmed.endswith("/"):
            trimmed = trimmed + "index.html" if trimmed else "index.html"

        # Security: Construct path safely and validate it's within base_dir
        # Use Path.joinpath which is safer than string concatenation
        base_dir_resolved = base_dir.resolve()
        try:
            # Normalize the path by joining parts
            path_parts = [p for p in trimmed.split("/") if p and p != "."]
            safe_path = Path(*path_parts)

            # Resolve to absolute path and ensure it's within base_dir
            full_path = (base_dir / safe_path).resolve()

            # Verify the resolved path is within base_dir (prevents path traversal)
            try:
                full_path.relative_to(base_dir_resolved)
            except ValueError:
                abort(403, "Path traversal detected")

        except (ValueError, OSError):
            abort(403, "Invalid path")

        if not full_path.exists():
            # Try adding index.html for directory paths
            index_path = full_path / "index.html"
            if index_path.exists():
                # Re-validate the index.html path
                try:
                    index_path.resolve().relative_to(base_dir_resolved)
                except ValueError:
                    abort(403, "Path traversal detected")
                full_path = index_path
            else:
                abort(404)

        # Determine mimetype from the file path
        ext = full_path.suffix.lower()
        mimetypes = {
            '.html': 'text/html',
            '.css': 'text/css',
            '.js': 'application/javascript',
            '.json': 'application/json',
            '.png': 'image/png',
            '.jpg': 'image/jpeg',
            '.jpeg': 'image/jpeg',
            '.gif': 'image/gif',
            '.svg': 'image/svg+xml',
            '.webp': 'image/webp',
            '.woff': 'font/woff',
            '.woff2': 'font/woff2',
            '.ttf': 'font/ttf',
            '.eot': 'application/vnd.ms-fontobject',
        }
        mimetype = mimetypes.get(ext, 'application/octet-stream')

        # Use the relative path from base_dir for send_from_directory
        relative_path = str(full_path.relative_to(base_dir_resolved))
        return send_from_directory(str(base_dir_resolved), relative_path, mimetype=mimetype)

    # Error handlers
    @app.errorhandler(400)
    def bad_request(error):
        return jsonify({"error": "Bad request", "message": str(error)}), 400

    @app.errorhandler(404)
    def not_found(error):
        return jsonify({"error": "Not found", "message": str(error)}), 404

    @app.errorhandler(413)
    def file_too_large(error):
        return jsonify({"error": "File too large", "message": "Maximum file size is 100MB"}), 413

    @app.errorhandler(500)
    def internal_error(error):
        return jsonify({"error": "Internal server error", "message": str(error)}), 500

    return app


# Create the application instance
app = create_app()


if __name__ == "__main__":
    # Use configuration and environment variables
    from config import Config
    debug_mode = Config.DEBUG or os.getenv("FLASK_DEBUG", "false").lower() == "true"
    host = os.getenv("FLASK_HOST", "127.0.0.1")  # Default to localhost, not 0.0.0.0
    port = int(os.getenv("FLASK_PORT", "5001"))
    if debug_mode and host not in ("127.0.0.1", "localhost", "::1"):
        # The Werkzeug debugger allows code execution; never expose it on the network.
        logger.warning("Debug mode disabled: refusing to serve the debugger on %s", host)
        debug_mode = False
    app.run(host=host, port=port, debug=debug_mode)
