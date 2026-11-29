"""Persistable keyboard bindings for the main arranger controls."""

import json
from pathlib import Path

BINDINGS_FILE = (Path.home() / "Library" / "Application Support"
                 / "Arranger Keyboard" / "key_bindings.json")

# action id, display label
BINDABLE = [
    ("volume_up", "MAIN VOLUME +"),
    ("volume_down", "MAIN VOLUME \u2212"),
    ("acmp", "ACMP"),
    ("sync", "SYNC START"),
    ("start", "START / STOP"),
    ("intro", "INTRO"),
    ("main_a", "MAIN A"),
    ("main_b", "MAIN B"),
    ("fill", "FILL"),
    ("ending", "ENDING"),
]

DEFAULTS = {"start": "space"}


def load_bindings():
    data = {}
    try:
        data = json.loads(BINDINGS_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        pass
    except Exception as exc:
        print("Key bindings unavailable (%s)." % exc)
    result = dict(DEFAULTS)
    if isinstance(data, dict):
        for key, action in data.items():
            if isinstance(key, str) and isinstance(action, str):
                result[key] = action
    return result


def save_bindings(bindings):
    try:
        BINDINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = BINDINGS_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(bindings, indent=2, sort_keys=True),
                       encoding="utf-8")
        tmp.replace(BINDINGS_FILE)
        return True
    except Exception as exc:
        print("Could not save key bindings (%s)." % exc)
        return False


def action_for(bindings, key_name):
    """Return the action bound to a pygame key name, if any."""
    for action, key in bindings.items():
        if key and key == key_name:
            return action
    return None
