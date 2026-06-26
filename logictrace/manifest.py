import json
from pathlib import Path

DEFAULT_MANIFEST_PATH = "./target/manifest.json"


def load_manifest(path: str = DEFAULT_MANIFEST_PATH) -> dict:
    manifest_path = Path(path)
    if not manifest_path.exists():
        raise FileNotFoundError(f"manifest.json not found at {path}. Run `dbt compile` first.")
    with open(manifest_path) as f:
        return json.load(f)


def get_node(manifest: dict, model_name: str) -> dict:
    for key, node in manifest["nodes"].items():
        if node["name"] == model_name:
            return node
    raise ValueError(f"Model '{model_name}' not found in manifest.")


def get_parents(manifest: dict, node: dict) -> list[dict]:
    parent_ids = node.get("depends_on", {}).get("nodes", [])
    parents = []
    for parent_id in parent_ids:
        if parent_id in manifest["nodes"]:
            parents.append(manifest["nodes"][parent_id])
        elif parent_id in manifest.get("sources", {}):
            parents.append(manifest["sources"][parent_id])
    return parents
