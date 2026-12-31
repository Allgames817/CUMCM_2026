"""Replay the five submitted scheduling policies using local contest workbooks."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
RISK = [
    "--candidate", "risk", "--alpha", "0.8", "--feedback-rule", "cplus",
    "--forecast-policy", "v2_weekday4w_load_pv7d",
]
INTRADAY = ["--mode", "main", "--hours", "6,12,18"]
PRICE = ["--price-mode", "causal_s4_mean7"]
CASES = {
    "q1": ("q1_cycle", 20260910, ["--role", "main"]),
    "q2": ("q2_start_rerun", 20260910, [*RISK, "--run-id", "Q2"]),
    "q3": ("q3_sequential", 20260911, INTRADAY),
    "q42": ("q4_2_start_rerun", 20260911, [*RISK, *PRICE, "--run-id", "Q42"]),
    "q43": ("q4_3_sequential", 20260911, [
        *INTRADAY, *PRICE, "--alpha", "0.8",
        "--evening-load-correct", "--evening-residual-recalibrate",
    ]),
}


def run_module(module, args, env, log):
    with log.open("x", encoding="utf-8") as handle:
        result = subprocess.run(
            [sys.executable, "-B", "-m", f"src.microgrid.{module}", *args],
            cwd=ROOT, env=env, stdout=handle, stderr=subprocess.STDOUT,
        )
    if result.returncode:
        sys.stderr.write(log.read_text(encoding="utf-8")[-2000:])
        raise SystemExit(f"{module} failed. See {log}")


def compare(key, metrics, reference):
    """Compare only the reporting period, at the paper's two-decimal precision."""
    item = metrics.get("evaluation", metrics)
    if key == "q1":
        expected_period = metrics["physical_slots"] == 144
    else:
        expected_period = item["days"] == 334
    observed = {name: round(item[name], 2) for name in reference}
    return {
        "case": key,
        "actual": observed,
        "expected": reference,
        "matched": expected_period and observed == reference,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=["all", *CASES], default="all")
    parser.add_argument("--attachments", type=Path, default=ROOT / "data/raw/C题/附件",
                        help="Directory containing 附件1.xlsx through 附件4.xlsx and 附件5/result1.xlsx")
    parser.add_argument("--output", type=Path, help="New directory, default outputs/<timestamp>")
    parser.add_argument("--jobs", choices=range(1, 5), type=int, default=1)
    args = parser.parse_args()
    attachments = args.attachments.resolve()
    manifest = json.loads((ROOT / "problem/source_manifest.json").read_text(encoding="utf-8"))
    for entry in manifest["files"]:
        path = attachments / Path(entry["path"]).relative_to("data/raw/C题/附件")
        if not path.is_file():
            parser.error(f"Missing workbook {path}. See README.md or supply --attachments.")
    out = (args.output or ROOT / "outputs" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")).resolve()
    if out.exists():
        parser.error(f"Output already exists. Choose a new path: {out}")
    out.mkdir(parents=True)
    env = dict(os.environ, PYTHONUTF8="1", CUMCM_ATTACHMENTS=str(attachments),
               OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")
    print(f"Verifying workbooks and preparing inputs in {out}", flush=True)
    run_module("data", ["--output-dir", out / "inputs"], env, out / "prepare.log")
    expected = json.loads((ROOT / "problem/reference.json").read_text(encoding="utf-8"))

    def replay(key):
        module, seed, flags = CASES[key]
        cli_args = [*flags, "--output-dir", out / key]
        if key != "q1":
            cli_args.extend(["--inputs", out / "inputs/inputs.npz"])
        print(f"{key}: running", flush=True)
        run_module(module, cli_args, dict(env, CUMCM_RANDOM_SEED=str(seed)), out / f"{key}.log")
        metrics = json.loads((out / key / "metrics.json").read_text(encoding="utf-8"))
        comparison = compare(key, metrics, expected[key])
        status = "OK" if comparison["matched"] else "DIFFERENCE"
        print(f"{key}: {status} {comparison['actual']}", flush=True)
        return comparison

    keys = list(CASES) if args.case == "all" else [args.case]
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        summaries = list(pool.map(replay, keys))
    summary_file = out / "comparison.json"
    summary_file.write_text(json.dumps(summaries, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(summary_file)
    if not all(result["matched"] for result in summaries):
        raise SystemExit("Some results differ from the reference. Inspect comparison.json.")


if __name__ == "__main__":
    main()
