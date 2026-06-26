import json
import os
import sys
from pathlib import Path

CONFIG_PATH = Path.home() / ".logictrace" / "config.json"


def get_api_key() -> str:
    if key := os.environ.get("ANTHROPIC_API_KEY"):
        return key
    if CONFIG_PATH.exists():
        return json.loads(CONFIG_PATH.read_text())["api_key"]
    print("No API key found. Run `logictrace auth` or set ANTHROPIC_API_KEY.")
    sys.exit(1)


def save_api_key(key: str) -> None:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps({"api_key": key}))
    CONFIG_PATH.chmod(0o600)
