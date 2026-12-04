# Server-Konfiguration

Bereitstellungs-Einstellungen für Duckling: API-Schlüssel, Orchestrierungs-Engine, strukturierte Logs und Connector-Allowlists. Getrennt von Sitzungs-Konvertierungseinstellungen in der UI/API (`/api/settings`).

Siehe die vollständige englische Referenz in [Server Configuration](../../deployment/server-config.md) (gleiche Pfade und Variablen).

## Wichtige Umgebungsvariablen

| Variable | Beschreibung |
|----------|--------------|
| `DUCKLING_CONFIG_FILE` | Pfad zu JSON/YAML-Serverkonfiguration |
| `DUCKLING_API_KEY` | Erfordert `X-Api-Key` auf `/api/*` (außer Health/Docs) |
| `DUCKLING_LOG_FORMAT` | `text` oder `json` |
| `DUCKLING_ENGINE_KIND` | `local`, `rq` oder `ray` |
| `DUCKLING_RQ_REDIS_URL` | Redis-URL für RQ-Modus |
| `DUCKLING_GUNICORN_WORKERS` | Gunicorn-Worker-Prozesse im Docker-Image (Standard `1` mit der lokalen Engine, `4` mit `rq`/`ray`). Mit der lokalen Engine, die Jobs im Speicher hält, immer `1` |
| `DUCKLING_GUNICORN_THREADS` | Threads pro Worker (Standard `8` mit der lokalen Engine, `2` mit `rq`/`ray`) |
| `DUCKLING_RATELIMIT_ENABLED` | Ratenbegrenzung pro Client ein/aus (Standard `true`; siehe [Sicherheit](security.md#ratenbegrenzung)) |
| `DUCKLING_RATELIMIT_DEFAULT` | Limit für die meisten `/api`-Endpunkte (Standard `600 per minute`) |
| `DUCKLING_RATELIMIT_CONVERT` | Limit für Endpunkte, die Konvertierungen starten (Standard `30 per minute`) |
| `DUCKLING_RATELIMIT_HEAVY` | Limit für Installationen, Modell-Downloads, Doku-Builds und Massenlöschungen (Standard `5 per minute`) |
| `DUCKLING_RATELIMIT_STORAGE_URI` | Zählerspeicher (Standard `memory://`); `redis://…` teilt die Zähler zwischen Workern |
| `DUCKLING_TRUSTED_PROXIES` | Anzahl der Reverse-Proxys, deren `X-Forwarded-For`-Eintrag für die Client-Adresse vertraut wird (Standard `0`) |

## Orchestrierung

| Modus | Verhalten |
|-------|-----------|
| **local** (Standard) | Konvertierungen im API-Prozess |
| **rq** / **ray** | Adapter vorhanden; verteilte Ausführung erfordert Worker-Integration |

Compose definiert `redis`- und `rq-worker`-Dienste. Ray/jobkit: optional `backend/requirements-orchestration.txt`.

Weitere Details: [Skalierung](scaling.md), [Sicherheit](security.md), [Konvertierungs-API](../api/conversion.md#connector-batch-endpoint).
