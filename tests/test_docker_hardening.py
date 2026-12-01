import json
import re
from pathlib import Path

import pytest


PROJECT_ROOT = Path(__file__).parent.parent


def _read(path: str) -> str:
    return (PROJECT_ROOT / path).read_text(encoding="utf-8")


def test_backend_dockerfile_upgrades_os_packages_for_trivy():
    dockerfile = _read("backend/Dockerfile")
    assert "apt-get upgrade -y --no-install-recommends" in dockerfile
    assert "FROM python-deps AS production" in dockerfile
    assert "apt-get purge -y --auto-remove build-essential" in dockerfile


def test_frontend_dockerfile_runs_as_non_root():
    dockerfile = _read("frontend/Dockerfile")
    assert "USER nginxuser" in dockerfile
    assert "FROM nginx:1.29-alpine3.22 AS production" in dockerfile
    assert "RUN apk upgrade --no-cache" in dockerfile


def test_prod_compose_has_restricted_runtime_defaults():
    compose = _read("docker-compose.prod.yml")
    assert "read_only: true" in compose
    assert "cap_drop:" in compose
    assert "- ALL" in compose
    assert "no-new-privileges:true" in compose
    assert "tmpfs:" in compose


def test_publish_workflow_has_security_gates():
    workflow = _read(".github/workflows/publish-docker.yml")
    assert "id-token: write" in workflow
    assert "Install Trivy CLI" in workflow
    assert "sudo apt-get install -y trivy" in workflow
    assert "trivy image --severity HIGH,CRITICAL --exit-code 1 --ignore-unfixed --scanners vuln" in workflow
    assert "docker run --rm aquasec/trivy" not in workflow
    assert "--severity HIGH,CRITICAL --exit-code 1" in workflow
    assert "cosign sign --yes" in workflow
    assert "syft " in workflow


def test_publish_workflow_supports_manual_and_prerelease_tags():
    workflow = _read(".github/workflows/publish-docker.yml")
    assert "workflow_dispatch:" in workflow
    assert "v*-beta*" in workflow
    assert "v*-alpha*" in workflow
    assert "publish_docs:" in workflow
    assert "set_docs_default:" in workflow
    assert "Resolve version and docs options" in workflow
    assert "needs.publish.outputs.publish_docs == 'true'" in workflow
    assert "--also-registry ghcr.io/" in workflow
    assert "Free runner disk space" in workflow
    assert "BUILDKIT_MAX_PARALLELISM=1" in workflow
    assert "Skipping mike set-default" in _read(".github/workflows/deploy-docs-version.yml")


def test_tests_workflow_rehearses_publish_docker_scan_gates():
    workflow = _read(".github/workflows/test.yml")
    assert "Docker publish rehearsal (PR gate)" in workflow
    assert "--platform linux/amd64" in workflow
    assert "--sbom" in workflow
    assert "--provenance" in workflow
    assert "Install Trivy CLI" in workflow
    assert "sudo apt-get install -y trivy" in workflow
    assert "docker save -o trivy-images/duckling-backend-${{ steps.version.outputs.version }}.tar" in workflow
    assert "docker save -o trivy-images/duckling-frontend-${{ steps.version.outputs.version }}.tar" in workflow
    assert "--input trivy-images/duckling-backend-${{ steps.version.outputs.version }}.tar" in workflow
    assert "--input trivy-images/duckling-frontend-${{ steps.version.outputs.version }}.tar" in workflow


def test_backend_config_uses_writable_db_path_for_docker():
    config = _read("backend/config.py")
    assert 'DATA_FOLDER = Path("/app/data")' in config
    assert "DATABASE_PATH = DATA_FOLDER / \"history.db\"" in config


def test_backend_requirements_pin_cve_fixes_for_image_scans():
    requirements = _read("backend/requirements.txt")
    assert "jaraco.context==6.1.0" in requirements or "jaraco.context>=6.1.0" in requirements
    assert "wheel==0.46.2" in requirements or "wheel>=0.46.2" in requirements


def test_backend_requirements_exclude_ray_from_default_image():
    """Ray ships Java JARs that can fail Trivy publish gates; keep it optional."""
    requirements = _read("backend/requirements.txt")
    assert "ray>=" not in requirements
    assert "docling-jobkit>=" not in requirements
    orchestration = _read("backend/requirements-orchestration.txt")
    assert "ray>=" in orchestration
    assert "docling-jobkit>=" in orchestration


def test_backend_requirements_pin_dependabot_security_fixes():
    requirements = _read("backend/requirements.txt")
    assert "python-dotenv>=" in requirements
    assert "python-dotenv==1.0.0" not in requirements
    assert "pytest>=" in requirements
    assert "pytest==7.4.3" not in requirements


def test_backend_includes_pymupdf_for_issue68_prerender():
    """MuPDF prerender + font preflight (issue #68) require pymupdf and font packages."""
    requirements = _read("backend/requirements.txt")
    dockerfile = _read("backend/Dockerfile")
    assert "pymupdf>=" in requirements
    assert "fonts-liberation" in dockerfile
    assert "fonts-dejavu-core" in dockerfile


def test_frontend_lockfile_pins_patched_runtime_deps():
    lockfile = _read("frontend/package-lock.json")
    axios_version = json.loads(lockfile)["packages"]["node_modules/axios"]["version"]
    assert _axios_version_is_patched(axios_version)
    assert '"node_modules/vitest"' in lockfile
    assert '"version": "4.1.' in lockfile


def _axios_version_is_patched(version: str) -> bool:
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        return False
    return tuple(map(int, version.split("."))) >= (1, 19, 0)


@pytest.mark.parametrize(
    ("version", "expected"),
    [
        ("1.18.9", False),
        ("1.19.0", True),
        ("1.19.1", True),
        ("1.20.0", True),
        ("2.0.0", True),
        ("1.19.0-rc.1", False),
    ],
)
def test_axios_patched_version_minimum(version, expected):
    assert _axios_version_is_patched(version) is expected


def test_backend_dockerfile_enforces_cve_fix_versions():
    dockerfile = _read("backend/Dockerfile")
    assert "scripts/harden_python_packages.py" in dockerfile
    assert "python scripts/harden_python_packages.py" in dockerfile
    assert "--no-deps" not in dockerfile
    script = _read("backend/scripts/harden_python_packages.py")
    assert "jaraco.context>=" in script
    assert "wheel>=" in script
    assert "remove_legacy_metadata" in script
    assert "remove_legacy_ensurepip_wheels" not in script
    assert "importlib.import_module(\"pip\")" in script


def test_docker_build_script_supports_dual_registry_push():
    script = _read("scripts/docker-build.sh")
    assert "--also-registry" in script
    assert "build_tag_args" in script


def test_docker_build_script_forces_plain_progress_logging():
    script = _read("scripts/docker-build.sh")
    assert "export BUILDKIT_PROGRESS=plain" in script
    assert "run_cmd()" in script
    assert "docker buildx build \\" in script
    assert "--progress=plain \\" in script
    assert "--platform)" in script
    assert "DUCKLING_BUILD_PLATFORMS" in script
    assert "if [ \"$ENABLE_SBOM\" = true ]" in script
    assert "if [ \"$ENABLE_PROVENANCE\" = true ]" in script
    assert "if [ \"$PUSH\" = true ]" in script
    assert "${ENABLE_SBOM:+--sbom=true}" not in script
    assert "${ENABLE_PROVENANCE:+--provenance=true}" not in script
    assert "${PUSH:+--push}" not in script
    # macOS /bin/bash 3.2: "${arr[@]}" with set -u errors when arr is empty; use ${arr[@]+"${arr[@]}"}
    assert 'BUILDX_FLAGS[@]+"${BUILDX_FLAGS[@]}"' in script
    assert 'BUILDX_OUTPUT_FLAGS[@]+"${BUILDX_OUTPUT_FLAGS[@]}"' in script
