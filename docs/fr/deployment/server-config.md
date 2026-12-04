# Configuration serveur

Paramètres de déploiement Duckling : clé API, moteur d'orchestration, journaux structurés et listes autorisées pour connecteurs. Distincts des réglages de conversion par session (UI/API `/api/settings`).

Référence complète (anglais) : [Server Configuration](../../deployment/server-config.md).

## Variables d'environnement clés

| Variable | Description |
|----------|-------------|
| `DUCKLING_CONFIG_FILE` | Chemin vers un fichier JSON/YAML |
| `DUCKLING_API_KEY` | Exige `X-Api-Key` sur `/api/*` (sauf health/docs) |
| `DUCKLING_LOG_FORMAT` | `text` ou `json` |
| `DUCKLING_ENGINE_KIND` | `local`, `rq` ou `ray` |
| `DUCKLING_RQ_REDIS_URL` | URL Redis pour le mode RQ |
| `DUCKLING_GUNICORN_WORKERS` | Processus worker Gunicorn dans l'image Docker (défaut `1` avec le moteur local, `4` avec `rq`/`ray`). Toujours `1` avec le moteur local, qui garde les tâches en mémoire |
| `DUCKLING_GUNICORN_THREADS` | Threads par worker (défaut `8` avec le moteur local, `2` avec `rq`/`ray`) |
| `DUCKLING_RATELIMIT_ENABLED` | Limitation du débit par client activée/désactivée (défaut `true` ; voir [Sécurité](security.md#limitation-du-debit)) |
| `DUCKLING_RATELIMIT_DEFAULT` | Limite pour la plupart des points de terminaison `/api` (défaut `600 per minute`) |
| `DUCKLING_RATELIMIT_CONVERT` | Limite pour les points de terminaison qui lancent des conversions (défaut `30 per minute`) |
| `DUCKLING_RATELIMIT_HEAVY` | Limite pour les installations, téléchargements de modèles, builds de la documentation et suppressions en masse (défaut `5 per minute`) |
| `DUCKLING_RATELIMIT_STORAGE_URI` | Stockage des compteurs (défaut `memory://`) ; `redis://…` les partage entre workers |
| `DUCKLING_TRUSTED_PROXIES` | Nombre de proxys inverses dont l'entrée `X-Forwarded-For` est fiable pour l'adresse du client (défaut `0`) |

## Orchestration

| Mode | Comportement |
|------|--------------|
| **local** (défaut) | Conversions dans le processus API |
| **rq** / **ray** | Adaptateurs présents ; exécution distribuée via workers |

Compose inclut les services `redis` et `rq-worker`. Ray/jobkit : optionnel via `backend/requirements-orchestration.txt`.

Voir aussi [Mise à l'échelle](scaling.md), [Sécurité](security.md), [API Conversion](../api/conversion.md#connector-batch-endpoint).
