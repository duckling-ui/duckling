# Sicherheit

Sicherheits-Best-Practices und Härtungsleitfaden für Duckling.

## Zusammenfassung des Sicherheits-Audits

Letztes Audit: Dezember 2025

### Schwachstellen-Status

| Kategorie | Status | Hinweise |
|----------|--------|-------|
| Abhängigkeits-Schwachstellen | ✅ Behoben | flask-cors, gunicorn, werkzeug aktualisiert |
| Flask-Debug-Modus | ✅ Behoben | Nutzung von Umgebungsvariablen |
| Pfad-Traversal | ✅ Behoben | Pfadvalidierung ergänzt |
| SQL-Injection | ✅ Geschützt | SQLAlchemy-ORM mit parametrierten Abfragen |
| XSS (Cross-Site Scripting) | ⚠️ Gemindert | `dangerouslySetInnerHTML` nur für vertrauenswürdige Dokumente |
| CORS | ✅ Konfiguriert | In der Entwicklung auf localhost-Ursprünge beschränkt |

---

## Checkliste Produktionsbereitstellung

Vor dem Produktions-Deployment sicherstellen:

- [ ] Umgebungsvariable `FLASK_DEBUG=false` setzen
- [ ] Starke Umgebungsvariable `SECRET_KEY` setzen
- [ ] `FLASK_HOST` passend setzen (nicht 0.0.0.0, außer hinter Reverse-Proxy)
- [ ] CORS-Ursprünge in `backend/duckling.py` an Ihre Domain anpassen
- [ ] In der Produktion HTTPS verwenden (über Reverse-Proxy konfigurieren)
- [ ] `MAX_CONTENT_LENGTH` für Ihren Anwendungsfall setzen
- [ ] Bei Bedarf hochgeladene Dateierweiterungen prüfen und einschränken
- [ ] `DUCKLING_API_KEY` (oder `api_key` in [Server-Konfigurationsdatei](server-config.md)) setzen und TLS am Reverse-Proxy
- [ ] `DUCKLING_LOG_FORMAT=json` für strukturierte Produktionslogs
- [ ] `DUCKLING_CONFIG_FILE` für zentralisierte Bereitstellungseinstellungen

---

## API-Schlüssel-Authentifizierung

Ist `DUCKLING_API_KEY` gesetzt, erfordert Duckling auf allen `/api/*`-Anfragen (außer Health und eingebetteten Docs) den Header:

```http
X-Api-Key: your-secret-key
```

Konfiguration über Umgebungsvariable oder `api_key` in der [Server-Konfiguration](server-config.md). Die Frontend-Build-Umgebung kann `VITE_API_KEY` setzen.

Bei fehlendem oder falschem Schlüssel: **401 Unauthorized**.

---

## Umgebungsvariablen

| Variable | Standard | Beschreibung |
|----------|---------|-------------|
| `FLASK_DEBUG` | `false` | Debug-Modus aktivieren (niemals in Produktion) |
| `FLASK_HOST` | `127.0.0.1` | Bind-Adresse |
| `FLASK_PORT` | `5001` | Lausch-Port |
| `SECRET_KEY` | *(generiert)* | Flask-Secret. Ohne Angabe wird ein zufälliger Schlüssel erzeugt und in `.secret_key` im Datenordner gespeichert; bekannte Platzhalterwerte werden abgelehnt |
| `MAX_CONTENT_LENGTH` | `104857600` | Maximale Upload-Größe in Bytes (100 MB) |

!!! danger "Secret Key"
    Erzeugen Sie für die Produktion einen sicheren Secret Key:

    ```bash
    python -c "import secrets; print(secrets.token_hex(32))"
    ```

---

## Sicherheitsmaßnahmen

### Backend-Sicherheit

#### 1. Konfiguration über Umgebung

- Debug-Modus standardmäßig deaktiviert
- Secret Keys aus Umgebungsvariablen
- Standard-Bindung an localhost (127.0.0.1)

#### 2. Eingabevalidierung

- Validierung von Datei-Uploads (Whitelist der Erweiterungen)
- Dateigrößenlimits (Standard 100 MB)
- Längenlimits und Bereinigung von Suchanfragen

#### 3. Schutz vor Pfad-Traversal

- Alle Dateiauslieferungs-Endpunkte validieren Pfade
- Aufgelöste Pfade gegen erlaubte Verzeichnisse prüfen
- Verzeichnis-Traversal-Sequenzen blockieren

```python
def validate_path(path: str, allowed_dir: str) -> bool:
    """Sicherstellen, dass der Pfad das erlaubte Verzeichnis nicht verlässt."""
    resolved = os.path.realpath(path)
    return resolved.startswith(os.path.realpath(allowed_dir))
```

#### 4. Datenbanksicherheit

- SQLAlchemy-ORM verhindert SQL-Injection
- Parametrierte Abfragen für alle DB-Operationen
- LIKE-Platzhalter in Suchanfragen escaped

#### 5. CORS-Konfiguration

- Ursprünge in der Entwicklung auf localhost beschränkt
- Für Produktions-Deployments konfigurierbar

### Frontend-Sicherheit

#### 1. Inhaltssicherheit

- Dokumentation wird als vertrauenswürdiges, vom Backend erzeugtes HTML gerendert
- Kein benutzergenerierter Inhalt als HTML

#### 2. API-Kommunikation

- Alle API-Aufrufe nutzen typisierte Schnittstellen
- Fehlerantworten werden kontrolliert behandelt

---

## HTTPS-Konfiguration

### Let's Encrypt mit Certbot

```bash
# certbot installieren
sudo apt install certbot python3-certbot-nginx

# Zertifikat beziehen
sudo certbot --nginx -d docling.example.com

# Automatische Erneuerung (meist bereits eingerichtet)
sudo certbot renew --dry-run
```

### Nginx SSL-Konfiguration

```nginx
server {
    listen 443 ssl http2;
    server_name docling.example.com;

    ssl_certificate /etc/letsencrypt/live/docling.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/docling.example.com/privkey.pem;

    # Moderne SSL-Konfiguration
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers ECDHE-ECDSA-AES128-GCM-SHA256:ECDHE-RSA-AES128-GCM-SHA256;
    ssl_prefer_server_ciphers off;

    # HSTS
    add_header Strict-Transport-Security "max-age=63072000" always;
}
```

---

## Ratenbegrenzung

### Integrierte Limits

Das Backend begrenzt Anfragen pro Client-IP-Adresse mit Flask-Limiter. Die Begrenzung ist standardmäßig aktiv; eine begrenzte Anfrage erhält `429 Too Many Requests` mit einem `Retry-After`-Header.

| Variable | Standard | Gilt für |
|----------|----------|----------|
| `DUCKLING_RATELIMIT_ENABLED` | `true` | Mit `false` wird die Begrenzung abgeschaltet |
| `DUCKLING_RATELIMIT_DEFAULT` | `600 per minute` | Alle `/api`-Endpunkte, die unten nicht aufgeführt sind |
| `DUCKLING_RATELIMIT_CONVERT` | `30 per minute` | Starten von Konvertierungen (`/api/convert*`), Erzeugen von Chunks, Ändern der OCR-Einstellungen |
| `DUCKLING_RATELIMIT_HEAVY` | `5 per minute` | Installation von OCR-Backends, Modell-Downloads, Doku-Builds, Verlauf leeren, Bereinigung, Abgleich |
| `DUCKLING_RATELIMIT_STORAGE_URI` | `memory://` | Speicherort der Zähler |
| `DUCKLING_TRUSTED_PROXIES` | `0` | Anzahl der Reverse-Proxys, deren `X-Forwarded-For`-Eintrag vertraut wird |

`/api/health`, die eingebettete Dokumentation und `/api/convert/<job_id>/status` (wird während einer Konvertierung abgefragt) sind ausgenommen. Eine Batch-Anfrage zählt als eine Anfrage; ihre Größe wird separat durch `DUCKLING_MAX_BATCH_ITEMS` begrenzt.

Limit-Werte verwenden die Flask-Limiter-Syntax und lassen sich kombinieren, zum Beispiel `10 per minute;200 per hour`.

!!! warning "Zähler und mehrere Worker"
    Mit `memory://` führt jeder Gunicorn-Worker eigene Zähler, sodass das effektive Limit ungefähr dem konfigurierten Wert mal der Anzahl der Worker entspricht. Für exakte Limits einen gemeinsamen Speicher verwenden (`redis://host:6379/1`). `docker-compose.yml` tut dies standardmäßig.

!!! warning "Hinter einem Reverse-Proxy"
    Hinter einem Proxy scheint jede Anfrage vom Proxy zu kommen. Setzen Sie `DUCKLING_TRUSTED_PROXIES` auf die Anzahl der Proxys vor dem Backend (die mitgelieferten Compose-Dateien setzen `1` für das Frontend-nginx). Belassen Sie den Wert bei `0`, wenn Clients das Backend direkt erreichen, da sie sonst `X-Forwarded-For` fälschen könnten, um die Limits zu umgehen.

### Nginx Rate Limiting

Für ein zusätzliches Limit am Rand des Netzwerks:

```nginx
# Ratenlimit-Zone definieren
limit_req_zone $binary_remote_addr zone=api:10m rate=10r/s;

server {
    location /api/ {
        limit_req zone=api burst=20 nodelay;
        proxy_pass http://localhost:5001;
    }
}
```

---

## Sicherheit bei Datei-Uploads

### Erlaubte Erweiterungen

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

### Dateinamen-Bereinigung

```python
from werkzeug.utils import secure_filename

def sanitize_filename(filename: str) -> str:
    """Dateinamen für sichere Speicherung bereinigen."""
    return secure_filename(filename)
```

---

## Sicherheits-Header

### Nginx-Header

```nginx
add_header X-Frame-Options "SAMEORIGIN" always;
add_header X-Content-Type-Options "nosniff" always;
add_header X-XSS-Protection "1; mode=block" always;
add_header Referrer-Policy "strict-origin-when-cross-origin" always;
add_header Content-Security-Policy "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline';" always;
```

### Flask-Header

```python
@app.after_request
def add_security_headers(response):
    response.headers['X-Frame-Options'] = 'SAMEORIGIN'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-XSS-Protection'] = '1; mode=block'
    return response
```

---

## Abhängigkeits-Sicherheit

### Python-Abhängigkeiten

```bash
# pip-audit installieren
pip install pip-audit

# Audit ausführen
cd backend
source venv/bin/activate
pip-audit
```

### Node.js-Abhängigkeiten

```bash
# npm audit ausführen
cd frontend
npm audit

# Schwachstellen beheben
npm audit fix
```

---

## Meldung von Schwachstellen

Wenn Sie eine Sicherheitslücke entdecken:

1. **Kein** öffentliches Issue eröffnen
2. Die Maintainer direkt per E-Mail informieren mit:
   - Beschreibung der Schwachstelle
   - Schritten zur Reproduktion
   - Möglicher Auswirkung
   - Vorschlag zur Behebung (optional)

Wir antworten innerhalb von 48 Stunden und arbeiten mit Ihnen an:

- Bestätigung der Schwachstelle
- Entwicklung einer Korrektur
- Abstimmung der Offenlegung

---

## Bekannte Einschränkungen

1. **XSS im Dokumentations-Viewer**: Das Dokumentationspanel nutzt `dangerouslySetInnerHTML` für aus Markdown konvertiertes HTML. Das ist akzeptabel, weil:
   - Dokumentation nur aus lokalen Dateien kommt
   - Kein benutzergenerierter Inhalt gerendert wird
   - Inhalte serverseitig mit einer vertrauenswürdigen Markdown-Bibliothek erzeugt werden

2. **Lokaler Dateizugriff**: Die Anwendung liest und schreibt in konfigurierte Verzeichnisse. Dateisystem-Berechtigungen angemessen setzen.

3. **Keine Authentifizierung**: Die Anwendung ist für lokale/persönliche Nutzung gedacht und enthält keine Benutzerauthentifizierung. Bei Multi-User-Deployments Authentifizierung über Reverse-Proxy oder Middleware ergänzen.

