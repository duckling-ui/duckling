"""API rate limiting for the Duckling backend.

Limits are per client IP address and configured through environment variables
(see ``Config`` in ``config.py``):

- ``DUCKLING_RATELIMIT_ENABLED``     turn limiting on/off (default: on)
- ``DUCKLING_RATELIMIT_DEFAULT``     every ``/api`` endpoint not listed below
- ``DUCKLING_RATELIMIT_CONVERT``     endpoints that start conversions
- ``DUCKLING_RATELIMIT_HEAVY``       package installs, model downloads, docs
                                     builds and bulk deletes
- ``DUCKLING_RATELIMIT_STORAGE_URI`` where counters live (default: in memory,
                                     which is per worker process; use
                                     ``redis://`` to share them across workers)
- ``DUCKLING_TRUSTED_PROXIES``       number of reverse proxies in front of the
                                     backend whose ``X-Forwarded-For`` entry is
                                     trusted for the client address (default 0)

Limit strings use the Flask-Limiter syntax, e.g. ``"30 per minute"`` or
``"5/minute;100/hour"``.
"""

from __future__ import annotations

from flask import current_app, jsonify
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

def default_limit() -> str:
    """Limit for every endpoint without a more specific one."""
    return current_app.config["RATELIMIT_API_DEFAULT"]


# Limits are callables resolved per request from the app config, so the values
# always come from the app handling the request.
limiter = Limiter(key_func=get_remote_address, default_limits=[default_limit])


def convert_limit() -> str:
    """Limit for endpoints that start conversions (CPU/GPU heavy, outbound fetches)."""
    return current_app.config["RATELIMIT_CONVERT"]


def heavy_limit() -> str:
    """Limit for rarely needed, expensive or destructive operations."""
    return current_app.config["RATELIMIT_HEAVY"]


def init_rate_limiting(app) -> None:
    """Attach the limiter to the app and register the 429 response."""
    limiter.init_app(app)

    @app.errorhandler(429)
    def rate_limit_exceeded(error):
        return jsonify({
            "error": "Too many requests",
            "message": f"Rate limit exceeded: {error.description}. Please retry later.",
        }), 429
