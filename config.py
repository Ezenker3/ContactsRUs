import json
import os

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")

REQUIRED_KEYS = ("api_key", "credentials_path")


def config_exists():
    return os.path.isfile(CONFIG_PATH)


def load_config():
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    missing = [k for k in REQUIRED_KEYS if not data.get(k)]
    if missing:
        raise ValueError(f"config.json is missing required keys: {', '.join(missing)}")
    return data


def save_config(api_key, credentials_path):
    data = {"api_key": api_key, "credentials_path": credentials_path}
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    return data
