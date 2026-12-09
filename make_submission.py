"""Build a clean submission ZIP: no secrets, no installed packages.

    python make_submission.py            # writes ../Final_Project_AI_Agent_submission.zip

Leaves out .env (your API key), .venv, frontend/node_modules, frontend/dist, caches and .DS_Store.
.env.example is included so the grader can see which settings exist. Before writing, it scans every
included file for the key in .env and for anything that looks like an API key, and stops if it finds one.
"""
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT.parent / f"{ROOT.name}_submission.zip"
SKIP_DIRS = {".venv", "venv", "node_modules", "dist", "__pycache__", ".pytest_cache", ".git", ".streamlit"}
SKIP_FILES = {".env", ".DS_Store"}
# Looks like a real key. The fake key in tests/test_agent.py (redaction test) is allowed.
KEY_PATTERNS = [re.compile(r"AIza[0-9A-Za-z_\-]{30,}"), re.compile(r"sk-[A-Za-z0-9]{20,}")]
ALLOWED_FAKE = {"AIzaSyA1234567890abcdefghijklmnopqrstuv"}


def configured_key():
    env = ROOT / ".env"
    if not env.exists():
        return ""
    for line in env.read_text(encoding="utf-8").splitlines():
        if line.startswith("LLM_API_KEY="):
            return line.split("=", 1)[1].strip()
    return ""


def files():
    for p in sorted(ROOT.rglob("*")):
        rel = p.relative_to(ROOT)
        if p.is_dir() or any(part in SKIP_DIRS for part in rel.parts) or p.name in SKIP_FILES:
            continue
        if p.name.startswith(".env") and p.name != ".env.example":
            continue  # .env.local, .env.prod, ...
        yield p, rel


def main():
    key, problems, chosen = configured_key(), [], list(files())
    for p, rel in chosen:
        try:
            text = p.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        if key and key in text:
            problems.append(f"{rel}: contains the API key from .env")
        for pat in KEY_PATTERNS:
            if any(m not in ALLOWED_FAKE for m in pat.findall(text)):
                problems.append(f"{rel}: contains something that looks like an API key")
    if problems:
        print("Not written. Remove these first:\n  " + "\n  ".join(problems))
        sys.exit(1)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for p, rel in chosen:
            z.write(p, Path(ROOT.name) / rel)
    names = zipfile.ZipFile(OUT).namelist()
    assert not any(n.endswith("/.env") or "/.venv/" in n or "node_modules" in n for n in names)
    print(f"Wrote {OUT} ({len(names)} files, {OUT.stat().st_size / 1e6:.1f} MB). "
          "Checked: no .env, .venv or node_modules, no API keys.")


if __name__ == "__main__":
    main()
