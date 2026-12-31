"""Parsing and file utilities for the representative day."""
import hashlib
import json
from pathlib import Path
import re
from datetime import time


def endpoint_minutes(value):
    # Syntactic parser only: the caller interprets these minutes as starts.
    if isinstance(value, time):
        if value.second or value.microsecond:
            raise ValueError('non-minute time label')
        return value.hour*60+value.minute
    match = re.fullmatch(r'(\d{1,2}):(\d{1,2})(?:\+([01]))?', str(value))
    if not match:
        raise ValueError(f'Unrecognized label: {value}')
    h, m, d = int(match[1]), int(match[2]), int(match[3] or 0)
    if h > 24 or m >= 60 or (h == 24 and m):
        raise ValueError('Invalid time')
    return h*60+m+d*1440


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def dump(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)+'\n', encoding='utf-8')
