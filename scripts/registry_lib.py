"""Shared fail-closed registry, path and schema operations."""
import json
import csv
from pathlib import Path
from jsonschema import Draft202012Validator
from project_lib import ROOT, load_json, sha256_file


def local(root, value):
    path = (root / value).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError(f"Path outside repository: {value}")
    return path


def validate(kind, record, root=ROOT):
    schema = load_json(root / "schemas" / f"{kind}.schema.json")
    if schema is None:
        raise ValueError(f"Missing schema: {kind}")
    Draft202012Validator.check_schema(schema)
    errors = sorted(Draft202012Validator(schema).iter_errors(record), key=lambda e: str(e.path))
    if errors:
        raise ValueError("; ".join(f"{list(e.path)}: {e.message}" for e in errors))


def records(root, path):
    data = load_json(root / path, [])
    if not isinstance(data, list):
        raise ValueError(f"{path} must be an array")
    return data


def index(items, key):
    result = {}
    for item in items:
        value = item.get(key)
        if not value or value in result:
            raise ValueError(f"Missing/duplicate {key}: {value}")
        result[value] = item
    return result


def hashes_ok(root, hashes):
    return bool(hashes) and all(local(root, p).is_file() and sha256_file(local(root, p)) == h for p, h in hashes.items())


def csv_records(root, path):
    file = root / path
    if not file.exists():
        return []
    with file.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def refs(value):
    return [s.strip() for s in (value or "").split(";") if s.strip()]
