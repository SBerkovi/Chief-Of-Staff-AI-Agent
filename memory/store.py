"""Persistent profile memory (preferences, goals, past decisions). Synthetic data only; never commit real data."""
import json
from pathlib import Path

PROFILE_PATH = Path(__file__).resolve().parent.parent / "data" / "profile.json"
# Used only if data/profile.json is missing (run data/make_data.py to create it).
DEFAULT_PROFILE = {"preferences": {"work_day_start": "09:00", "work_day_end": "18:00"}, "goals": [], "decisions": []}


def load_profile(path: str | Path = PROFILE_PATH) -> dict:
    file = Path(path)
    if not file.exists():
        return json.loads(json.dumps(DEFAULT_PROFILE))  # deep copy
    data = json.loads(file.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Profile must be a JSON object")
    return data


def save_profile(path: str | Path, profile: dict) -> None:
    file = Path(path)
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(profile, indent=2), encoding="utf-8")


def retrieve_relevant_profile(profile: dict, task: str) -> dict:
    # Baseline: inject the whole stored profile (NOT selective retrieval).
    # Planned: add a selective strategy (e.g. keyword match on goals/preferences)
    # and compare it against this baseline.
    return profile
