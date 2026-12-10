"""Reads the company list (Greenhouse board names) from a JSON file."""
import json


def load_tokens(path="config/companies.json"):
    """Read the list of Greenhouse board tokens from the config file."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            tokens = json.load(f)
    except (OSError, json.JSONDecodeError) as err:
        raise RuntimeError(f"Could not read {path}: {err}")

    if not isinstance(tokens, list) or not all(isinstance(t, str) for t in tokens):
        raise RuntimeError(f"{path} must be a JSON list of strings")
    return tokens
