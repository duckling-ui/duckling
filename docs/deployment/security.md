# Security

Security best practices and hardening guide for Duckling.

## Security Audit Summary

Last audit: December 2025

### Vulnerability Status

| Category | Status | Notes |
|----------|--------|-------|
| Dependency vulnerabilities | ✅ Fixed | Updated flask-cors, gunicorn, werkzeug |
| Flask debug mode | ✅ Fixed | Now uses environment variables |
| Path traversal | ✅ Fixed | Added path validation |
| SQL injection | ✅ Protected | Using SQLAlchemy ORM with parameterized queries |
| XSS (Cross-Site Scripting) | ⚠️ Mitigated | Uses dangerouslySetInnerHTML for trusted docs only |
| CORS | ✅ Configured | Restricted to localhost origins in development |

---

## Production Deployment Checklist

Before deploying to production, ensure:

- [ ] Set `FLASK_DEBUG=false` environment variable
- [ ] Set a strong `SECRET_KEY` environment variable
- [ ] Configure `FLASK_HOST` appropriately (not 0.0.0.0 unless behind reverse proxy)
- [ ] Update CORS origins in `backend/duckling.py` to match your domain
- [ ] Use HTTPS in production (configure via reverse proxy)
- [ ] Set appropriate `MAX_CONTENT_LENGTH` for your use case
- [ ] Review and restrict file upload extensions if needed
- [ ] Set `DUCKLING_API_KEY` (or `api_key` in [server config file](server-config.md)) and terminate TLS at your reverse proxy
- [ ] Set `DUCKLING_LOG_FORMAT=json` for structured production logs
- [ ] Configure `DUCKLING_CONFIG_FILE` for centralized deploy settings

---

## API key authentication

When `DUCKLING_API_KEY` is set, Duckling requires the header on all `/api/*` requests except health and embedded docs:

```http
X-Api-Key: your-secret-key
```

Configure via environment variable or `api_key` in [Server Configuration](server-config.md). The frontend build can set `VITE_API_KEY` so the UI sends the header automatically.

**401 Unauthorized** is returned when the key is missing or wrong.

!!! tip "Defense in depth"
    Even with API key auth, place Duckling behind HTTPS and restrict network access. The API key protects programmatic access; it does not replace network-level controls.

---

| Variable | Default | Description |
|----------|---------|-------------|
| `FLASK_DEBUG` | `false` | Enable debug mode (never in production) |
| `FLASK_HOST` | `127.0.0.1` | Host to bind to |
| `FLASK_PORT` | `5001` | Port to listen on |
| `SECRET_KEY` | *(generated)* | Flask secret key. If unset, a random key is generated and stored in `.secret_key` in the data folder; known placeholder values are rejected |
| `MAX_CONTENT_LENGTH` | `104857600` | Max upload size in bytes (100MB) |

!!! danger "Secret Key"
    Generate a secure secret key for production:

    ```bash
    python -c "import secrets; print(secrets.token_hex(32))"
    ```

---

## Security Measures

### Container Runtime Hardening

Duckling production compose files support hardened container defaults:

- run containers with a read-only root filesystem
- drop all Linux capabilities (`cap_drop: ["ALL"]`)
- enforce `no-new-privileges`
- use explicit writable `tmpfs` mounts for transient runtime paths
- run backend/frontend as non-root users inside the image

For production-like runs, use:

```bash
docker-compose -f docker-compose.yml -f docker-compose.prod.yml up -d
```

For pre-built images, `docker-compose.prebuilt.yml` includes the same hardening defaults.

### Container Supply Chain Hardening

The Docker image publish workflow includes:

- vulnerability scanning gate (Trivy, fails on `HIGH` and `CRITICAL`; installs `trivy` on the runner, `docker pull`s the published tags, then runs `trivy image` so registry authentication matches the workflow logins)
- SBOM generation (Syft SPDX JSON artifacts)
- build provenance enabled for `buildx` publishes
- keyless image signing (Cosign)

These controls are defined in `.github/workflows/publish-docker.yml`.

### Backend Security

#### 1. Environment-Based Configuration

- Debug mode disabled by default
- Secret keys loaded from environment variables
- Host binding defaults to localhost (127.0.0.1)

#### 2. Input Validation

- File upload validation (extension whitelist)
- File size limits (100MB default)
- Search query length limits and sanitization

#### 3. Path Traversal Protection

- All file serving endpoints validate paths
- Resolved paths checked against allowed directories
- Directory traversal sequences blocked

```python
def validate_path(path: str, allowed_dir: str) -> bool:
    """Ensure path doesn't escape allowed directory."""
    resolved = os.path.realpath(path)
    return resolved.startswith(os.path.realpath(allowed_dir))
```

#### 4. Database Security

- SQLAlchemy ORM prevents SQL injection
- Parameterized queries for all database operations
- LIKE wildcards escaped in search queries

#### 5. CORS Configuration

- Origins restricted to localhost in development
- Configurable for production deployments

### Frontend Security

#### 1. Content Security

- Documentation rendering uses trusted backend-generated HTML
- No user-generated content rendered as HTML

#### 2. API Communication

- All API calls use typed interfaces
- Error responses handled gracefully

---

## HTTPS Configuration

### Let's Encrypt with Certbot

```bash
# Install certbot
sudo apt install certbot python3-certbot-nginx

# Obtain certificate
sudo certbot --nginx -d docling.example.com

# Auto-renewal (usually configured automatically)
sudo certbot renew --dry-run
```

### Nginx SSL Configuration

```nginx
server {
    listen 443 ssl http2;
    server_name docling.example.com;

    ssl_certificate /etc/letsencrypt/live/docling.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/docling.example.com/privkey.pem;

    # Modern SSL configuration
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers ECDHE-ECDSA-AES128-GCM-SHA256:ECDHE-RSA-AES128-GCM-SHA256;
    ssl_prefer_server_ciphers off;

    # HSTS
    add_header Strict-Transport-Security "max-age=63072000" always;
}
```

---

## Rate Limiting

### Built-in limits

The backend limits requests per client IP address with Flask-Limiter. Limiting is on by default and a limited request gets `429 Too Many Requests` with a `Retry-After` header.

| Variable | Default | Applies to |
|----------|---------|------------|
| `DUCKLING_RATELIMIT_ENABLED` | `true` | Set to `false` to turn limiting off |
| `DUCKLING_RATELIMIT_DEFAULT` | `600 per minute` | Every `/api` endpoint not listed below |
| `DUCKLING_RATELIMIT_CONVERT` | `30 per minute` | Starting conversions (`/api/convert*`), generating chunks, updating OCR settings |
| `DUCKLING_RATELIMIT_HEAVY` | `5 per minute` | OCR backend installs, model downloads, docs builds, clearing history, cleanup, reconcile |
| `DUCKLING_RATELIMIT_STORAGE_URI` | `memory://` | Where counters are stored |
| `DUCKLING_TRUSTED_PROXIES` | `0` | Number of reverse proxies whose `X-Forwarded-For` entry is trusted |

`/api/health`, the embedded docs site and `/api/convert/<job_id>/status` (polled while a conversion runs) are exempt. A batch request counts as one request; its size is capped separately by `DUCKLING_MAX_BATCH_ITEMS`.

Limit values use the Flask-Limiter syntax and can be combined, for example `10 per minute;200 per hour`.

!!! warning "Counters and multiple workers"
    With `memory://` each Gunicorn worker keeps its own counters, so the effective limit is roughly the configured value times the number of workers. Use a shared store (`redis://host:6379/1`) for exact limits. `docker-compose.yml` does this by default.

!!! warning "Behind a reverse proxy"
    Behind a proxy every request appears to come from the proxy. Set `DUCKLING_TRUSTED_PROXIES` to the number of proxies in front of the backend (the bundled Compose files set `1` for the frontend nginx). Leave it at `0` when clients reach the backend directly, otherwise they could spoof `X-Forwarded-For` to avoid the limits.

### Nginx Rate Limiting

For an additional limit at the edge:

```nginx
# Define rate limit zone
limit_req_zone $binary_remote_addr zone=api:10m rate=10r/s;

server {
    location /api/ {
        limit_req zone=api burst=20 nodelay;
        proxy_pass http://localhost:5001;
    }
}
```

---

## File Upload Security

### Allowed Extensions

```python
ALLOWED_EXTENSIONS = {
    'pdf', 'docx', 'pptx', 'xlsx',
    'html', 'htm', 'md', 'markdown',
    'png', 'jpg', 'jpeg', 'tiff', 'gif', 'webp', 'bmp',
    'asciidoc', 'adoc', 'xml'
}

def allowed_file(filename: str) -> bool:
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS
```

### Filename Sanitization

```python
from werkzeug.utils import secure_filename

def sanitize_filename(filename: str) -> str:
    """Sanitize filename for safe storage."""
    return secure_filename(filename)
```

---

## Security Headers

### Nginx Headers

```nginx
add_header X-Frame-Options "SAMEORIGIN" always;
add_header X-Content-Type-Options "nosniff" always;
add_header X-XSS-Protection "1; mode=block" always;
add_header Referrer-Policy "strict-origin-when-cross-origin" always;
add_header Content-Security-Policy "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline';" always;
```

### Flask Headers

```python
@app.after_request
def add_security_headers(response):
    response.headers['X-Frame-Options'] = 'SAMEORIGIN'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-XSS-Protection'] = '1; mode=block'
    return response
```

---

## Dependency Security

### Python Dependencies

```bash
# Install pip-audit
pip install pip-audit

# Run audit
cd backend
source venv/bin/activate
pip-audit
```

When Docker publish workflows enforce Trivy scan gates, keep packaging-related Python dependencies in `backend/requirements.txt` at secure minimum versions (including `jaraco.context` and `wheel`) to avoid known high-severity CVEs during image scans. Keep Ray out of the default backend image requirements (use optional `backend/requirements-orchestration.txt`) because Ray ships Java JARs that can fail Trivy until upstream patches land.

For GitHub Dependabot/npm audit findings, bump direct frontend/backend dependencies and regenerate `frontend/package-lock.json`; use npm `overrides` for transitive packages when upstream pins lag (for example `minimatch`, `js-yaml`, `ws`, `nanoid`, `form-data`).

### Node.js Dependencies

```bash
# Run npm audit
cd frontend
npm audit

# Fix vulnerabilities
npm audit fix
```

---

## Reporting Vulnerabilities

If you discover a security vulnerability:

1. **Do NOT** open a public issue
2. Email the maintainers directly with:
   - Description of the vulnerability
   - Steps to reproduce
   - Potential impact
   - Suggested fix (if any)

We will respond within 48 hours and work with you to:

- Confirm the vulnerability
- Develop a fix
- Coordinate disclosure

---

## Known Limitations

1. **XSS in Documentation Viewer**: The docs panel uses `dangerouslySetInnerHTML` to render markdown-converted HTML. This is acceptable because:
   - Documentation is served from local files only
   - No user-generated content is rendered
   - Content is converted server-side with trusted markdown library

2. **Local File Access**: The application reads and writes files to configured directories. Ensure proper filesystem permissions.

3. **No Authentication**: This application is designed for local/personal use and does not include user authentication. For multi-user deployments, add authentication via a reverse proxy or middleware.

