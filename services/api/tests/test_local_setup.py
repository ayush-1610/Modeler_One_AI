"""T33: a local DEV run records a company's data permission and the model choice without Admin, and the pre-flight check
names a fix for each thing that would stop the run (deploy/dev/local_setup.py, deploy/dev/preflight.sh)."""

from __future__ import annotations

import importlib.util
import os
import stat
import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.req("T-33")
ROOT = Path(__file__).resolve().parents[3]
DEV = {"MODELER_DEV_AUTH": "1"}


def _setup():
    spec = importlib.util.spec_from_file_location("local_setup", ROOT / "deploy" / "dev" / "local_setup.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _actions(root: Path, tenant: str) -> list[str]:
    from modeler_project import FileProjectStore

    return [r.event.action for r in FileProjectStore(str(root)).audit(tenant).records()]


def test_refuses_without_dev_auth(tmp_path, capsys):
    code = _setup().run(["--service", "groq", "--reference", "demo", "--read-root", str(tmp_path)], env={})
    assert code == 2 and "MODELER_DEV_AUTH" in capsys.readouterr().err
    assert not (tmp_path / "dev" / "data_permissions.json").exists()


def test_refuses_a_non_local_api(tmp_path, capsys):
    code = _setup().run(["--service", "groq", "--reference", "demo", "--read-root", str(tmp_path),
                         "--api-url", "https://modeler.example.com"], env=DEV)
    assert code == 2 and "not local" in capsys.readouterr().err


def test_records_permission_and_model_with_audit(tmp_path):
    from modeler_api import platform_settings as ps
    from modeler_project import FileProjectStore
    from modeler_project.data_permissions import DataPermissions

    code = _setup().run(["--service", "groq", "--service", "nvidia", "--reference", "synthetic demo data",
                         "--chain", "qwen-coder", "--read-root", str(tmp_path)], env=DEV)
    assert code == 0
    perms = DataPermissions(FileProjectStore(str(tmp_path)), "dev")
    assert perms.allows("groq") and perms.allows("nvidia") and not perms.allows("bedrock")
    assert ps.chain_doc(str(tmp_path))["choices"] == ["qwen-coder"]
    actions = _actions(tmp_path, "dev")
    assert "company.data_permissions.set" in actions and "admin.agent.chain" in actions


def test_a_cloud_service_needs_a_reference(tmp_path, capsys):
    code = _setup().run(["--service", "groq", "--read-root", str(tmp_path)], env=DEV)
    assert code == 1 and "reference" in capsys.readouterr().err


# ---- preflight.sh with scripted fakes -------------------------------------------------------------------------------

def _fake(bin_dir: Path, name: str, exit_code: int) -> None:
    path = bin_dir / name
    path.write_text(f"#!/usr/bin/env bash\nexit {exit_code}\n")
    path.chmod(path.stat().st_mode | stat.S_IEXEC)


def _preflight(tmp_path: Path, *, good: bool, extra_env: dict | None = None, docker: Path | None = None) -> subprocess.CompletedProcess:
    root, bin_dir = tmp_path / "repo", tmp_path / "bin"
    web = root / "apps" / "web"
    (web / "node_modules").mkdir(parents=True)
    (web / "package.json").write_text("{}")
    (web / "package-lock.json").write_text("{}")
    bin_dir.mkdir()
    rc = 0 if good else 1
    for tool in ("npm", "docker"):
        _fake(bin_dir, tool, rc)
    if docker is not None:
        (bin_dir / "docker").write_text(docker.read_text())
        (bin_dir / "docker").chmod(0o755)
    browser = tmp_path / "chrome"
    browser.write_text("#!/bin/sh\n")
    browser.chmod(0o755)
    if not good:
        os.utime(web / "package-lock.json", (4_000_000_000, 4_000_000_000))   # newer than .next below
        (web / ".next").mkdir()
        os.utime(web / ".next", (1, 1))
    env = {"PATH": f"{bin_dir}:/usr/bin:/bin", "HOME": str(tmp_path), "PREFLIGHT_ROOT": str(root),
           "PREFLIGHT_LLM_CHECK": "true" if good else "false"}
    if good:
        env |= {"PLAYWRIGHT_CHROMIUM_EXECUTABLE": str(browser), "E2E_CAMPAIGN_WAIT_MIN": "60"}
    return subprocess.run(["bash", str(ROOT / "deploy" / "dev" / "preflight.sh")], env=env | (extra_env or {}),
                          capture_output=True, text=True, check=False)


def test_preflight_passes_when_everything_is_ready(tmp_path):
    result = _preflight(tmp_path, good=True)
    assert result.returncode == 0, result.stdout
    assert "all checks passed" in result.stdout


def test_preflight_names_a_fix_for_each_failed_check(tmp_path):
    result = _preflight(tmp_path, good=False)
    assert result.returncode == 1
    for fix in ("npm --prefix apps/web ci", "rm -rf apps/web/.next", "playwright install chromium",
                "start Docker Desktop", "llm_check", "export E2E_CAMPAIGN_WAIT_MIN"):
        assert fix in result.stdout, fix
    assert result.stdout.count("FAIL") == 6


def test_preflight_names_the_missing_engine_image_and_never_prints_a_secret(tmp_path):
    secret = "sk-test-secret-value"
    docker = tmp_path / "docker-src"     # running, but `docker image inspect` finds no image
    docker.write_text('#!/usr/bin/env bash\n[ "$1" = "image" ] && exit 1\nexit 0\n')
    docker.chmod(0o755)
    result = _preflight(tmp_path, good=True, extra_env={"GROQ_API_KEY": secret, "MODELER_ENGINE_IMAGE": "x:1"},
                        docker=docker)
    assert result.returncode == 1
    assert "docker build --platform linux/amd64" in result.stdout and "x:1" in result.stdout
    assert secret not in result.stdout + result.stderr


def test_a_second_run_keeps_the_services_an_earlier_run_allowed(tmp_path):
    from modeler_project import FileProjectStore
    from modeler_project.data_permissions import DataPermissions

    for service in ("groq", "nvidia"):
        assert _setup().run(["--service", service, "--reference", "demo", "--read-root", str(tmp_path)], env=DEV) == 0
    perms = DataPermissions(FileProjectStore(str(tmp_path)), "dev")
    assert perms.allows("groq") and perms.allows("nvidia")


def test_refuses_a_remote_store(capsys):
    code = _setup().run(["--service", "groq", "--reference", "demo", "--read-root", "s3://bucket/store"], env=DEV)
    assert code == 2 and "not a local path" in capsys.readouterr().err
