"""Policy tests: simple checks that the project files follow the rules we promised
(no secrets, safe Docker image, private files ignored, files with correct encoding)."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def text(name):
    return (ROOT / name).read_text(encoding="utf-8")


def source_files():
    skip = {"tests", "myenv", "venv", ".git", "__pycache__", "docs", "data"}
    return [p for p in ROOT.rglob("*.py") if not skip & set(p.relative_to(ROOT).parts)]


# ---------- secrets ----------
SECRET_ASSIGNMENT = re.compile(
    r"(?i)(api[_-]?key|secret|passwd|password|auth[_-]?token|access[_-]?token|bearer)\s*[:=]\s*[\"'][^\"']{6,}[\"']")
KNOWN_TOKENS = re.compile(r"(ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|xox[baprs]-[A-Za-z0-9-]{10,}|sk-[A-Za-z0-9]{20,}|hf_[A-Za-z0-9]{20,})")


def test_no_secrets_are_written_in_the_code_or_config_files():
    files = source_files() + [ROOT / "Dockerfile", ROOT / ".github" / "workflows" / "ci.yml"]
    files += list((ROOT / "config").glob("*.json"))
    for path in files:
        content = path.read_text(encoding="utf-8")
        assert not SECRET_ASSIGNMENT.search(content), f"possible secret in {path.name}"
        assert not KNOWN_TOKENS.search(content), f"possible access token in {path.name}"


def test_the_secret_scanner_itself_works():
    assert SECRET_ASSIGNMENT.search('API_KEY = "abcdef123456"')
    assert KNOWN_TOKENS.search("ghp_" + "a" * 30)
    assert not SECRET_ASSIGNMENT.search("board = 'stripe'")


# ---------- Docker ----------
def test_the_docker_image_does_not_run_as_root():
    dockerfile = text("Dockerfile")
    users = re.findall(r"(?m)^USER\s+(\S+)", dockerfile)
    assert users and users[-1] not in {"root", "0"}


def test_the_docker_base_image_has_a_version_and_is_not_latest():
    base = re.search(r"(?m)^FROM\s+(\S+)", text("Dockerfile")).group(1)
    assert ":" in base and not base.endswith(":latest")


def test_the_dockerfile_does_not_bake_secrets_into_environment_variables():
    env_lines = re.findall(r"(?mi)^\s*(?:ENV|ARG)\s+.*$", text("Dockerfile"))
    assert not [l for l in env_lines if re.search(r"(?i)password|secret|api_?key|access_?token", l)]


def test_dockerignore_keeps_private_and_unneeded_files_out_of_the_image():
    ignored = text(".dockerignore").split()
    for pattern in (".git", ".env", "*.pdf", "myenv", "tests"):
        assert pattern in ignored, f"{pattern} should be in .dockerignore"


def test_the_entrypoint_script_has_linux_line_endings():
    assert b"\r" not in (ROOT / "docker" / "entrypoint.sh").read_bytes()


def test_the_entrypoint_script_stops_on_errors():
    assert "set -e" in text("docker/entrypoint.sh")


# ---------- git ----------
def test_gitignore_keeps_private_files_out_of_git():
    ignored = text(".gitignore").split()
    for pattern in (".env", "*.pdf", "*.db"):
        assert pattern in ignored, f"{pattern} should be in .gitignore"


# ---------- requirements ----------
def test_requirements_are_plain_utf8_text_not_utf16():
    raw = (ROOT / "requirements.txt").read_bytes()
    assert b"\x00" not in raw and not raw.startswith((b"\xff\xfe", b"\xfe\xff"))
    raw.decode("utf-8")


def test_every_runtime_requirement_is_pinned_to_an_exact_version():
    lines = [l.strip() for l in text("requirements.txt").splitlines() if l.strip() and not l.startswith("#")]
    assert lines and all(re.fullmatch(r"[A-Za-z0-9_.\-\[\]]+==[^\s=]+", l) for l in lines), \
        [l for l in lines if not re.fullmatch(r"[A-Za-z0-9_.\-\[\]]+==[^\s=]+", l)]


def test_the_ci_requirements_do_not_need_pytorch():
    assert not re.search(r"(?mi)^(torch|sentence-transformers)", text("requirements-ci.txt"))


# ---------- the code itself ----------
def test_debug_mode_is_never_switched_on_in_the_code():
    assert not [p.name for p in source_files() if "debug=True" in p.read_text(encoding="utf-8")]


def test_ci_runs_the_tests_on_every_push():
    ci = text(".github/workflows/ci.yml")
    assert re.search(r"(?m)^on:\s*\n\s+push:", ci) and "pytest" in ci
