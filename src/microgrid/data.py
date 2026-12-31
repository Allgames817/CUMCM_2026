"""Read-only source conversion. No imputation, clipping, smoothing or fitting."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import numpy as np
import openpyxl


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def dump(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def attachment_dir(root):
    return Path(os.environ.get("CUMCM_ATTACHMENTS", root / "data/raw/C题/附件"))


def verify_raw(root):
    manifest = json.loads((root / "problem/source_manifest.json").read_text(encoding="utf-8"))
    hashes = {}
    for entry in manifest["files"]:
        relative = Path(entry["path"]).relative_to("data/raw/C题/附件")
        actual = sha256(attachment_dir(root) / relative)
        if actual != entry["sha256"]:
            raise ValueError("raw hash mismatch: " + entry["path"])
        hashes[entry["path"]] = actual
    return hashes


def numeric(values, label, positive=False):
    raw = np.asarray(values, dtype=object)
    if any(isinstance(v, (bool, str)) or v is None for v in raw.flat):
        raise ValueError(f"{label}: missing or nonnumeric input")
    arr = np.asarray(values, dtype=float)
    if not np.isfinite(arr).all() or (arr < 0).any() or (positive and (arr <= 0).any()):
        raise ValueError(f"{label}: outside finite nonnegative / positive price domain")
    return arr


def read_rows(path):
    book = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        return {sheet.title: list(sheet.values) for sheet in book.worksheets}
    finally:
        book.close()


def prepare(root, destination):
    from src.cumcm_data_audit import forecast_records, validate_dates, validate_endpoints
    before = verify_raw(root)
    base = attachment_dir(root)
    one = next(iter(read_rows(base / "附件1.xlsx").values()))
    validate_endpoints([r[0] for r in one[1:]])
    representative = numeric([r[1:4] for r in one[1:]], "S1")
    if representative.shape != (144, 3) or np.any(representative[:, 0] <= 0):
        raise ValueError("invalid S1 shape/prices")
    two = read_rows(base / "附件2.xlsx")
    load_rows, pv_rows = two["小区负载"], two["光伏发电实际功率"]
    for rows in (load_rows, pv_rows):
        validate_endpoints(rows[0][1:])
        validate_dates([r[0] for r in rows[1:]])
    days = [d.isoformat() for d in validate_dates([r[0] for r in load_rows[1:]])]
    load_kw = numeric([r[1:] for r in load_rows[1:]], "S2 load")
    pv_kw = numeric([r[1:] for r in pv_rows[1:]], "S2 PV")
    three = next(iter(read_rows(base / "附件3.xlsx").values()))
    forecast_records(three[1:])  # validates date groups, all four releases, 24 leads
    hourly = numeric([r[2:] for r in three[1:]], "S3").reshape(365, 4, 24)
    four = next(iter(read_rows(base / "附件4.xlsx").values()))
    validate_endpoints(four[0][1:])
    price_days = [d.isoformat() for d in validate_dates([r[0] for r in four[1:]])]
    prices = numeric([r[1:] for r in four[1:]], "S4", positive=True)
    if price_days != days or any(a.shape != (365, 144) for a in (load_kw, pv_kw, prices)):
        raise ValueError("source dates/dimensions differ")
    after = verify_raw(root)
    if before != after:
        raise ValueError("raw changed during conversion")
    destination.mkdir(parents=True, exist_ok=False)
    np.savez_compressed(destination / "inputs.npz", dates=np.asarray(days), load=load_kw / 6,
                        pv=pv_kw / 6, pv_kw=pv_kw, prices=prices, forecast_hourly_kw=hourly,
                        q1_load=representative[:, 1] / 6, q1_pv=representative[:, 2] / 6,
                        fixed_prices=representative[:, 0])
    metadata = {"raw_hashes": before, "output_sha256": sha256(destination / "inputs.npz"),
                "rules": ["Retain 144 ordered ten-minute labels; the solver maps each row to a slot start.",
                          "Power kW divided by 6 to obtain interval kWh; price unchanged in yuan/kWh.",
                          "S3 date inherited only after validating each four-row group; all releases retained separately.",
                          "No missing-value fill, outlier removal, clipping, smoothing or full-year parameter fit.",
                          "Verify the five required workbooks before and after conversion."],
                "forecast_interpolation": "Deferred to the selected scheduling policy.",
                "dates": [days[0], days[-1]], "days": len(days), "slots_per_day": 144,
                "evaluation_days": 334, "warmup_days": 31,
                "units": {"load": "kWh", "pv": "kWh", "pv_kw": "kW", "prices": "yuan/kWh",
                          "forecast_hourly_kw": "kW point forecasts"}}
    dump(destination / "metadata.json", metadata)
    dump(destination / "metrics.json", {"raw_files_verified": len(before), "days": 365,
                                        "slots_per_day": 144, "missing_imputed": 0,
                                        "outliers_removed": 0, "raw_unchanged": True})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    prepare(args.root.resolve(), args.output_dir)
