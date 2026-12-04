"""OCR helpers: Tesseract language codes, backend resolution and error detection.

These address issue #67 (C, D, E): Duckling's UI stores two-letter language
codes, the configured OCR backend may not exist on the current platform (the
default, ocrmac, is macOS-only), and an OCR failure must not be mistaken for an
unrelated conversion error or hidden behind a successful OCR-less result.
"""

import logging
import re
from copy import deepcopy
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

# UI / ISO 639-1 codes -> Tesseract traineddata names.
TESSERACT_LANGUAGE_MAP = {
    "en": "eng", "de": "deu", "fr": "fra", "es": "spa", "it": "ita", "pt": "por",
    "nl": "nld", "pl": "pol", "ru": "rus", "uk": "ukr", "cs": "ces", "el": "ell",
    "tr": "tur", "sv": "swe", "da": "dan", "fi": "fin", "no": "nor", "hu": "hun",
    "ro": "ron", "bg": "bul", "hr": "hrv", "sk": "slk", "sl": "slv",
    "ja": "jpn", "ko": "kor", "zh": "chi_sim", "zh-cn": "chi_sim", "zh-tw": "chi_tra",
    "ch_sim": "chi_sim", "ch_tra": "chi_tra",
    "ar": "ara", "he": "heb", "hi": "hin", "th": "tha", "vi": "vie",
    "id": "ind", "ms": "msa",
}

# Order in which a replacement is tried when the configured backend is missing.
OCR_BACKEND_FALLBACK_ORDER = ("ocrmac", "tesseract", "rapidocr", "easyocr")

# Substrings that mark a conversion error as an OCR failure. Deliberately
# narrow: generic words such as "GPU" or "cuda" match unrelated failures.
_OCR_ERROR_MARKERS = (
    "easyocr", "tesseract", "tesserocr", "ocrmac", "rapidocr", "ocroptions",
    "cysignals", "signal only works in main thread", "traineddata", "meta tensor",
)
_OCR_WORD = re.compile(r"\bocr\b", re.IGNORECASE)


def tesseract_languages(language: Any) -> List[str]:
    """Map a UI language setting to Tesseract traineddata names.

    Accepts a single code ("en"), several joined with "+" or "," ("en+ru"), or
    a list. Values that are already traineddata names ("eng", "chi_sim") pass
    through. Falls back to English when nothing usable is given.
    """
    if isinstance(language, (list, tuple)):
        tokens = [str(item) for item in language]
    elif isinstance(language, str):
        tokens = language.replace(",", "+").split("+")
    else:
        tokens = []

    mapped: List[str] = []
    for token in tokens:
        code = token.strip()
        if not code:
            continue
        name = TESSERACT_LANGUAGE_MAP.get(code.lower().replace("_", "-")) or TESSERACT_LANGUAGE_MAP.get(
            code.lower(), code
        )
        if name not in mapped:
            mapped.append(name)
    return mapped or ["eng"]


def is_ocr_error(error: Any) -> bool:
    """True when an exception message points at the OCR stage."""
    text = str(error)
    lowered = text.lower()
    return any(marker in lowered for marker in _OCR_ERROR_MARKERS) or bool(_OCR_WORD.search(text))


def _backend_available(backend: str) -> bool:
    # Imported lazily: routes.settings imports the services package.
    from routes.settings import check_ocr_backend_installed

    try:
        return bool(check_ocr_backend_installed(backend).get("available"))
    except Exception:
        logger.exception("Could not check OCR backend %s", backend)
        return False


def resolve_ocr_backend(settings: Optional[Dict[str, Any]]) -> Tuple[Dict[str, Any], Optional[str]]:
    """Swap an unavailable OCR backend for one that is installed.

    Returns the (possibly updated) settings and a warning describing the swap,
    or ``None`` when nothing changed. When no backend is available at all the
    settings are returned unchanged so the conversion fails with the real
    error instead of silently running without OCR.
    """
    resolved = deepcopy(settings or {})
    ocr = resolved.get("ocr") or {}
    if not ocr.get("enabled", True):
        return resolved, None

    backend = ocr.get("backend") or "easyocr"
    if _backend_available(backend):
        return resolved, None

    for candidate in OCR_BACKEND_FALLBACK_ORDER:
        if candidate != backend and _backend_available(candidate):
            resolved["ocr"] = {**ocr, "backend": candidate}
            return resolved, (
                f"OCR backend '{backend}' is not available on this system; used '{candidate}' instead."
            )
    return resolved, None
