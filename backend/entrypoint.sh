#!/usr/bin/env sh
# Production entrypoint for the Duckling backend.
#
# The local engine keeps jobs and its queue in process memory, so it must run
# in a single Gunicorn worker: with several, a status request can reach a
# process that has never seen the job (issue #67). Threads provide the HTTP
# concurrency instead. The rq and ray engines share state and may use more.
set -eu

ENGINE_KIND="${DUCKLING_ENGINE_KIND:-local}"
BIND="${DUCKLING_GUNICORN_BIND:-0.0.0.0:5001}"
TIMEOUT="${DUCKLING_GUNICORN_TIMEOUT:-300}"

if [ "$ENGINE_KIND" = "local" ]; then
  WORKERS="${DUCKLING_GUNICORN_WORKERS:-1}"
  THREADS="${DUCKLING_GUNICORN_THREADS:-8}"
  if [ "$WORKERS" -gt 1 ]; then
    echo "[entrypoint] DUCKLING_ENGINE_KIND=local keeps jobs in memory; using 1 worker instead of $WORKERS" >&2
    WORKERS=1
  fi
else
  WORKERS="${DUCKLING_GUNICORN_WORKERS:-4}"
  THREADS="${DUCKLING_GUNICORN_THREADS:-2}"
fi

echo "[entrypoint] engine=$ENGINE_KIND workers=$WORKERS threads=$THREADS bind=$BIND"
exec gunicorn \
  --bind "$BIND" \
  --workers "$WORKERS" \
  --threads "$THREADS" \
  --timeout "$TIMEOUT" \
  --access-logfile - \
  --error-logfile - \
  duckling:app
