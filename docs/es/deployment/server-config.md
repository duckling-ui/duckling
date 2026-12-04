# Configuración del servidor

Ajustes de despliegue de Duckling: clave API, motor de orquestación, registros estructurados y listas de conectores. Separados de los ajustes de conversión por sesión (UI/API `/api/settings`).

Referencia completa (inglés): [Server Configuration](../../deployment/server-config.md).

## Variables de entorno clave

| Variable | Descripción |
|----------|-------------|
| `DUCKLING_CONFIG_FILE` | Ruta a archivo JSON/YAML |
| `DUCKLING_API_KEY` | Requiere `X-Api-Key` en `/api/*` (excepto health/docs) |
| `DUCKLING_LOG_FORMAT` | `text` o `json` |
| `DUCKLING_ENGINE_KIND` | `local`, `rq` o `ray` |
| `DUCKLING_RQ_REDIS_URL` | URL Redis para modo RQ |
| `DUCKLING_GUNICORN_WORKERS` | Procesos worker de Gunicorn en la imagen Docker (predeterminado `1` con el motor local, `4` con `rq`/`ray`). Siempre `1` con el motor local, que guarda los trabajos en memoria |
| `DUCKLING_GUNICORN_THREADS` | Hilos por worker (predeterminado `8` con el motor local, `2` con `rq`/`ray`) |
| `DUCKLING_RATELIMIT_ENABLED` | Limitación de tasa por cliente activada/desactivada (predeterminado `true`; consulte [Seguridad](security.md#limitacion-de-tasa)) |
| `DUCKLING_RATELIMIT_DEFAULT` | Límite para la mayoría de los endpoints `/api` (predeterminado `600 per minute`) |
| `DUCKLING_RATELIMIT_CONVERT` | Límite para los endpoints que inician conversiones (predeterminado `30 per minute`) |
| `DUCKLING_RATELIMIT_HEAVY` | Límite para instalaciones, descargas de modelos, compilaciones de la documentación y borrados masivos (predeterminado `5 per minute`) |
| `DUCKLING_RATELIMIT_STORAGE_URI` | Almacén de contadores (predeterminado `memory://`); `redis://…` los comparte entre workers |
| `DUCKLING_TRUSTED_PROXIES` | Número de proxies inversos en cuya entrada `X-Forwarded-For` se confía para la dirección del cliente (predeterminado `0`) |

## Orquestación

| Modo | Comportamiento |
|------|----------------|
| **local** (predeterminado) | Conversiones en el proceso API |
| **rq** / **ray** | Adaptadores presentes; ejecución distribuida vía workers |

Compose define servicios `redis` y `rq-worker`. Ray/jobkit: opcional en `backend/requirements-orchestration.txt`.

Ver también [Escalado](scaling.md), [Seguridad](security.md), [API de conversión](../api/conversion.md#connector-batch-endpoint).
