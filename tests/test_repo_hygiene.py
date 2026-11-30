"""Garante que nada sensível seja versionado (token, config do usuário, endereços reais)."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def tracked_files() -> list[Path]:
    if not shutil.which("git") or not (ROOT / ".git").exists():
        pytest.skip("repositório git indisponível")
    out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout
    return [ROOT / n for n in out.decode().split("\0") if n]


def text_files():
    for path in tracked_files():
        if path.suffix.lower() in {".png", ".gif", ".ico", ".woff2", ".pyc"} or not path.is_file():
            continue
        try:
            yield path, path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue


def test_user_config_is_never_tracked():
    names = {p.name for p in tracked_files()}
    assert "config.json" not in names and "config.json.bad" not in names
    assert "config.json" in (ROOT / ".gitignore").read_text()


def test_example_config_has_no_token():
    import json
    assert json.loads((ROOT / "config.example.json").read_text())["token"] == ""


def test_no_token_like_values_in_repo():
    pattern = re.compile(r"(?:#t=|token=|\"token\"\s*:\s*\")([A-Za-z0-9_-]{24,})")
    offenders = [f"{p.relative_to(ROOT)}: {m.group(0)[:30]}" for p, t in text_files() for m in pattern.finditer(t)
                 if not p.relative_to(ROOT).as_posix().startswith("tests/")]
    assert not offenders, offenders


def test_no_personal_paths_or_emails():
    pattern = re.compile(r"C:\\Users\\(?!x\\)[A-Za-z0-9_.-]+|/home/(?!claude)[a-z0-9_-]+/|[\w.+-]+@(?!phone-remote\.local)[\w-]+\.[a-z]{2,}")
    offenders = [f"{p.relative_to(ROOT)}: {m.group(0)}" for p, t in text_files() for m in pattern.finditer(t)
                 if not p.relative_to(ROOT).as_posix().startswith(("tests/", "static/fonts", "static/LICENSE"))]
    assert not offenders, offenders
