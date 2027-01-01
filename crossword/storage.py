"""Small, inspectable artifacts. Replacing the file commits a whole record."""

import json
import hashlib
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / "private"
PUBLIC = ROOT / "artifacts"


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def compact(data):
    return json.dumps(
        data, ensure_ascii=False, separators=(",", ":"), sort_keys=True, allow_nan=False
    )


def key(value):
    return hashlib.sha256(compact(value).encode()).hexdigest()


def load(path):
    return Path(path).read_text(encoding="utf-8-sig")


def read(path):
    return json.loads(load(path))


def write(path, text):
    path = Path(path)
    path.parent.mkdir(exist_ok=True, parents=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf8", newline="\n")
    tmp.replace(path)


def save(path, data):
    write(path, json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def frozen(path, data):
    if path.exists():
        if read(path) != data:
            raise ValueError("Locked artifact differs: " + str(path))
    else:
        save(path, data)


def append(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("a", encoding="utf8") as f:
        f.write(compact(data) + "\n")


def lines(path):
    return [json.loads(s) for s in load(path).splitlines()] if path.exists() else []


def jsonl(path, rows):
    write(path, "".join(compact(x) + "\n" for x in rows))
