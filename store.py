"""JSON 파일 읽기/쓰기 (쓰는 도중 꺼져도 파일이 깨지지 않도록 임시파일 후 교체)."""
import json
import os
import config


def path(name: str) -> str:
    return os.path.join(config.PROJECT_ROOT, name)


def load(name: str, default):
    try:
        with open(path(name), encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, ValueError):
        return default


def save(name: str, data):
    tmp = path(name) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path(name))
