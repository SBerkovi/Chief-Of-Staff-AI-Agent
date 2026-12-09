"""Runtime skill discovery and loading.

The agent sees each skill's name + one-line description in its system prompt and decides
itself when to call the load_skill tool; the full instructions only enter the context then.
"""
import re
from pathlib import Path

SKILLS_DIR = Path(__file__).resolve().parent


def list_skills() -> list[dict]:
    out = []
    for p in sorted(SKILLS_DIR.glob("*/SKILL.md")):
        text = p.read_text(encoding="utf-8")
        name = re.search(r"^name:\s*(.+)$", text, re.M)
        desc = re.search(r"^description:\s*(.+)$", text, re.M)
        if name and desc:
            out.append({"name": name.group(1).strip(), "description": desc.group(1).strip()})
    return out


def load_skill(name: str) -> dict:
    names = [s["name"] for s in list_skills()]
    if name not in names:
        raise ValueError(f"No skill named {name!r}. Available: {names}")
    return {"skill": name, "instructions": (SKILLS_DIR / name / "SKILL.md").read_text(encoding="utf-8")}
