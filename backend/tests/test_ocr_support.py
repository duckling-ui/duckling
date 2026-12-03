"""Tests for the issue #67 OCR fixes: Tesseract language codes and engine,
backend resolution, and failing closed when OCR fails."""

import copy
from unittest.mock import patch

import pytest

from config import DEFAULT_CONVERSION_SETTINGS
from routes import settings as settings_routes
from services import ocr_support
from services.converter import ConversionJob, ConversionStatus, ConverterService
from services.ocr_support import is_ocr_error, resolve_ocr_backend, tesseract_languages


class TestTesseractLanguages:
    @pytest.mark.parametrize(
        "given,expected",
        [
            ("en", ["eng"]),
            ("ru", ["rus"]),
            ("zh", ["chi_sim"]),
            ("ch_tra", ["chi_tra"]),
            ("eng", ["eng"]),
            ("en+ru", ["eng", "rus"]),
            ("en, de", ["eng", "deu"]),
            (["en", "fr", "en"], ["eng", "fra"]),
            ("", ["eng"]),
            (None, ["eng"]),
        ],
    )
    def test_mapping(self, given, expected):
        assert tesseract_languages(given) == expected


class TestTesseractEngine:
    def test_converter_uses_cli_engine_with_traineddata_names(self):
        """The tesserocr engine cannot start in Duckling's worker threads."""
        from docling.datamodel.pipeline_options import TesseractCliOcrOptions

        settings = {"ocr": {"enabled": True, "backend": "tesseract", "language": "ru"}}
        options = ConverterService()._get_ocr_options(settings)
        assert isinstance(options, TesseractCliOcrOptions)
        assert options.lang == ["rus"]

    def test_availability_follows_the_binary(self, monkeypatch):
        monkeypatch.setattr(settings_routes.shutil, "which", lambda name: "/usr/bin/tesseract")
        status = settings_routes.check_ocr_backend_installed("tesseract")
        assert status["installed"] and status["available"]

        monkeypatch.setattr(settings_routes.shutil, "which", lambda name: None)
        status = settings_routes.check_ocr_backend_installed("tesseract")
        assert not status["available"]
        assert "binary" in status["error"]

    def test_tesseract_is_not_offered_as_a_pip_install(self):
        assert settings_routes.OCR_PACKAGES["tesseract"]["pip_installable"] is False


class TestIsOcrError:
    @pytest.mark.parametrize(
        "message",
        [
            "No module named 'tesserocr'",
            "signal only works in main thread of the main interpreter",
            "Tesseract is not available, aborting",
            "OCR engine failed to initialise",
            "Failed loading language 'en' (traineddata)",
        ],
    )
    def test_ocr_failures(self, message):
        assert is_ocr_error(message)

    @pytest.mark.parametrize(
        "message",
        ["CUDA out of memory", "GPU device not found", "Input document is not valid", "procrastination"],
    )
    def test_unrelated_failures(self, message):
        assert not is_ocr_error(message)


class TestResolveOcrBackend:
    def _resolve(self, monkeypatch, available, **ocr):
        monkeypatch.setattr(ocr_support, "_backend_available", lambda backend: backend in available)
        return resolve_ocr_backend({"ocr": {"enabled": True, **ocr}})

    def test_available_backend_is_kept(self, monkeypatch):
        settings, warning = self._resolve(monkeypatch, {"tesseract"}, backend="tesseract")
        assert settings["ocr"]["backend"] == "tesseract"
        assert warning is None

    def test_missing_backend_is_replaced_with_a_warning(self, monkeypatch):
        settings, warning = self._resolve(monkeypatch, {"tesseract", "easyocr"}, backend="ocrmac")
        assert settings["ocr"]["backend"] == "tesseract"
        assert "ocrmac" in warning and "tesseract" in warning

    def test_nothing_available_leaves_settings_alone(self, monkeypatch):
        settings, warning = self._resolve(monkeypatch, set(), backend="ocrmac")
        assert settings["ocr"] == {"enabled": True, "backend": "ocrmac"}
        assert warning is None

    def test_disabled_ocr_is_untouched(self, monkeypatch):
        monkeypatch.setattr(ocr_support, "_backend_available", lambda backend: False)
        settings, warning = resolve_ocr_backend({"ocr": {"enabled": False, "backend": "ocrmac"}})
        assert settings["ocr"]["backend"] == "ocrmac" and warning is None

    def test_input_is_not_mutated(self, monkeypatch):
        original = {"ocr": {"enabled": True, "backend": "ocrmac"}}
        monkeypatch.setattr(ocr_support, "_backend_available", lambda backend: backend == "tesseract")
        resolve_ocr_backend(original)
        assert original["ocr"]["backend"] == "ocrmac"


class TestFailClosed:
    def test_default_is_fail_closed(self):
        assert DEFAULT_CONVERSION_SETTINGS["ocr"]["allow_fallback_without_ocr"] is False

    def _job(self, tmp_path, allow_fallback):
        settings = copy.deepcopy(DEFAULT_CONVERSION_SETTINGS)
        settings["ocr"].update(backend="tesseract", allow_fallback_without_ocr=allow_fallback)
        pdf = tmp_path / "scan.pdf"
        pdf.write_bytes(b"%PDF-1.4\n%%EOF\n")
        return ConversionJob("job-ocr-test", str(pdf), "scan.pdf", settings=settings)

    def _run(self, job, get_converter):
        service = ConverterService()
        with patch.object(service, "_get_converter", side_effect=get_converter), patch(
            "services.converter.resolve_ocr_backend", side_effect=lambda s: (s, None)
        ):
            service._run_conversion(job)

    def test_ocr_failure_fails_the_job(self, tmp_path):
        calls = []

        def get_converter(settings):
            calls.append(settings["ocr"]["enabled"])
            raise RuntimeError("signal only works in main thread of the main interpreter")

        job = self._job(tmp_path, allow_fallback=False)
        self._run(job, get_converter)

        assert job.status == ConversionStatus.FAILED
        assert "OCR failed" in job.error and "tesseract" in job.error
        assert calls == [True], "must not retry without OCR"

    def test_opt_in_fallback_retries_without_ocr(self, tmp_path):
        calls = []

        def get_converter(settings):
            calls.append(settings["ocr"]["enabled"])
            raise RuntimeError("No module named 'tesserocr'")

        job = self._job(tmp_path, allow_fallback=True)
        self._run(job, get_converter)

        assert calls == [True, False], "opt-in fallback retries with OCR disabled"

    def test_unrelated_error_is_not_reported_as_ocr(self, tmp_path):
        def get_converter(settings):
            raise RuntimeError("CUDA out of memory")

        job = self._job(tmp_path, allow_fallback=False)
        self._run(job, get_converter)

        assert job.status == ConversionStatus.FAILED
        assert "OCR failed" not in job.error


class TestHistoryStatusMessages:
    """A job known only from history must not be described as failed while it runs."""

    @pytest.mark.parametrize(
        "status,message",
        [
            ("pending", "Conversion queued"),
            ("processing", "Conversion in progress"),
            ("completed", "Conversion completed"),
            ("failed", "Conversion failed"),
        ],
    )
    def test_status_message(self, client, status, message):
        entry = {"status": status, "confidence": None, "error_message": None}
        job_id = "123e4567-e89b-12d3-a456-426614174000"
        with patch("routes.convert.converter_service.get_job", return_value=None), patch(
            "routes.convert.history_service.get_entry", return_value=entry
        ):
            response = client.get(f"/api/convert/{job_id}/status")
        assert response.status_code == 200
        assert response.get_json()["message"] == message
