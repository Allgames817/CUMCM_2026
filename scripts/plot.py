from __future__ import annotations

import argparse
import csv
import re
import shutil
from pathlib import Path
from typing import Any, Sequence

from project_lib import ROOT, relative


SUPPORTED_TYPES = {
    "distribution", "missingness", "comparison", "fit", "residual", "error_slice",
    "sensitivity", "robustness", "convergence", "feasibility", "spatial",
    "network", "pareto", "line", "scatter", "bar", "grouped-bar", "histogram",
    "box", "violin", "heatmap", "correlation-matrix", "prediction-vs-actual",
    "roc", "confusion-matrix", "sensitivity-curve", "parameter-sweep",
    "pareto-frontier", "convergence-curve", "network-graph", "time-series",
    "uncertainty-interval",
}


def _scalar(value: str) -> Any:
    value = value.strip()
    if value.lower() in {"true", "false"}:
        return value.lower() == "true"
    if re.fullmatch(r"-?\d+", value):
        return int(value)
    try:
        return float(value)
    except ValueError:
        return value.strip("\"'")


def load_config(path: Path) -> dict[str, Any]:
    """Read the deliberately simple, dependency-free plotting YAML."""
    result: dict[str, Any] = {}
    stack: list[tuple[int, dict[str, Any]]] = [(-1, result)]
    for raw in path.read_text(encoding="utf-8").splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip())
        key, sep, value = raw.strip().partition(":")
        if not sep:
            raise ValueError(f"Invalid config line: {raw!r}")
        while stack[-1][0] >= indent:
            stack.pop()
        parent = stack[-1][1]
        if value.strip():
            parent[key] = _scalar(value)
        else:
            child: dict[str, Any] = {}
            parent[key] = child
            stack.append((indent, child))
    return result


def require_matplotlib() -> tuple[Any, Any]:
    try:
        import matplotlib.pyplot as plt
        from matplotlib import colormaps
    except ImportError as exc:
        raise RuntimeError(
            "plot.py requires the optional dependency matplotlib. "
            "Install it in the active environment before generating figures."
        ) from exc
    return plt, colormaps


def read_rows(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise ValueError(f"CSV has no header: {path}")
        return list(reader.fieldnames), list(reader)


def numeric(rows: Sequence[dict[str, str]], column: str) -> list[float]:
    values: list[float] = []
    for index, row in enumerate(rows, 2):
        try:
            values.append(float(row[column]))
        except KeyError as exc:
            raise ValueError(f"Unknown column {column!r}") from exc
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Non-numeric value in {column!r} at CSV row {index}") from exc
    return values


def _draw(ax: Any, figure_type: str, fields: list[str], rows: list[dict[str, str]],
          x: str | None, y: str | None, series: str | None) -> None:
    if figure_type in {"distribution", "histogram"}:
        column = y or x or fields[0]
        ax.hist(numeric(rows, column), bins="auto", color="#0173B2", edgecolor="white")
        ax.set_xlabel(column)
        ax.set_ylabel("Frequency")
    elif figure_type == "missingness":
        matrix = [[1 if not row.get(field, "").strip() else 0 for field in fields] for row in rows]
        ax.imshow(matrix, aspect="auto", interpolation="nearest", cmap="Greys")
        ax.set_xticks(range(len(fields)), fields, rotation=45, ha="right")
        ax.set_ylabel("Row")
    elif figure_type in {"heatmap", "confusion-matrix"}:
        columns = [item.strip() for item in (series or ",".join(fields)).split(",") if item.strip()]
        matrix = [[float(row[column]) for column in columns] for row in rows]
        image = ax.imshow(matrix, aspect="auto", interpolation="nearest", cmap="viridis")
        ax.figure.colorbar(image, ax=ax)
        ax.set_xticks(range(len(columns)), columns, rotation=45, ha="right")
    elif figure_type in {"network", "network-graph"}:
        if not x or not y:
            raise ValueError("network requires --x source and --y target columns")
        nodes = sorted({row[x] for row in rows} | {row[y] for row in rows})
        import math
        positions = {
            node: (math.cos(2 * math.pi * i / max(len(nodes), 1)),
                   math.sin(2 * math.pi * i / max(len(nodes), 1)))
            for i, node in enumerate(nodes)
        }
        for row in rows:
            start, end = positions[row[x]], positions[row[y]]
            ax.annotate("", xy=end, xytext=start, arrowprops={"arrowstyle": "->", "alpha": .5})
        for node, (px, py) in positions.items():
            ax.scatter([px], [py], color="#0173B2")
            ax.text(px, py, node, fontsize=8, ha="center", va="bottom")
        ax.axis("off")
    elif figure_type in {"box", "violin"}:
        columns = [item.strip() for item in (series or y or ",".join(fields)).split(",") if item.strip()]
        values = [numeric(rows, column) for column in columns]
        (ax.boxplot if figure_type == "box" else ax.violinplot)(values)
        ax.set_xticks(range(1, len(columns) + 1), columns)
        ax.set_ylabel(y or "Value")
    elif figure_type == "correlation-matrix":
        columns = [item.strip() for item in (series or ",".join(fields)).split(",") if item.strip()]
        arrays = [numeric(rows, column) for column in columns]
        import statistics
        matrix = []
        for left in arrays:
            row_values = []
            for right in arrays:
                left_mean, right_mean = statistics.fmean(left), statistics.fmean(right)
                numerator = sum((a - left_mean) * (b - right_mean) for a, b in zip(left, right))
                denominator = (
                    sum((a - left_mean) ** 2 for a in left) *
                    sum((b - right_mean) ** 2 for b in right)
                ) ** 0.5
                row_values.append(numerator / denominator if denominator else 0.0)
            matrix.append(row_values)
        image = ax.imshow(matrix, vmin=-1, vmax=1, cmap="coolwarm")
        ax.figure.colorbar(image, ax=ax)
        ax.set_xticks(range(len(columns)), columns, rotation=45, ha="right")
        ax.set_yticks(range(len(columns)), columns)
    else:
        if not x or not y:
            raise ValueError(f"{figure_type} requires --x and --y columns")
        x_values = numeric(rows, x)
        y_columns = [item.strip() for item in (series or y).split(",") if item.strip()]
        kind = {
            "comparison": "bar", "bar": "bar", "grouped-bar": "bar",
            "feasibility": "scatter", "spatial": "scatter", "pareto": "scatter",
            "pareto-frontier": "scatter", "scatter": "scatter",
            "prediction-vs-actual": "scatter",
        }.get(figure_type, "line")
        for offset, column in enumerate(y_columns):
            values = numeric(rows, column)
            if kind == "bar":
                width = 0.8 / max(len(y_columns), 1)
                ax.bar([value + offset * width for value in x_values], values, width=width, label=column)
            elif kind == "scatter":
                ax.scatter(x_values, values, label=column)
            else:
                ax.plot(x_values, values, marker="o", markersize=3, label=column)
        ax.set_xlabel(x)
        ax.set_ylabel(", ".join(y_columns))
        if len(y_columns) > 1:
            ax.legend()
        if figure_type == "residual":
            ax.axhline(0, color="black", linewidth=.8)
        if figure_type == "prediction-vs-actual":
            low = min(x_values + numeric(rows, y_columns[0]))
            high = max(x_values + numeric(rows, y_columns[0]))
            ax.plot([low, high], [low, high], "--", color="black", linewidth=.8)
        if figure_type == "uncertainty-interval" and len(y_columns) >= 3:
            ax.fill_between(x_values, numeric(rows, y_columns[1]), numeric(rows, y_columns[2]), alpha=.2)


def register_figure(root: Path, metadata: dict[str, str]) -> None:
    registry = root / "paper" / "figure_registry.csv"
    if not registry.exists():
        raise FileNotFoundError(f"Figure registry does not exist: {registry}")
    with registry.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = list(reader.fieldnames or [])
        existing = list(reader)
    figure_id = metadata["figure_id"]
    if any(row.get("figure_id") == figure_id for row in existing):
        raise ValueError(f"Duplicate figure_id: {figure_id}")
    row = {field: metadata.get(field, "") for field in fields}
    with registry.open("a", encoding="utf-8", newline="") as handle:
        csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore").writerow(row)


def generate(root: Path, input_csv: Path, figure_id: str, figure_type: str,
             x: str | None, y: str | None, caption: str, x_unit: str = "",
             y_unit: str = "", series: str | None = None, title: str = "",
             register: bool = True, config_path: Path | None = None) -> list[Path]:
    if figure_type not in SUPPORTED_TYPES:
        raise ValueError(f"Unsupported figure type {figure_type!r}; choose from {sorted(SUPPORTED_TYPES)}")
    config = load_config(config_path or root / "configs" / "plotting.yaml")
    style, output = config["style"], config["output"]
    plt, _ = require_matplotlib()
    fields, rows = read_rows(input_csv)
    plt.rcParams.update({
        "font.family": style["font_family"], "font.size": style["font_size"],
        "axes.titlesize": style["title_size"],
    })
    fig, ax = plt.subplots(figsize=(style["width_inches"], style["height_inches"]))
    _draw(ax, figure_type, fields, rows, x, y, series)
    if title:
        ax.set_title(title)
    if x_unit and ax.get_xlabel():
        ax.set_xlabel(f"{ax.get_xlabel()} ({x_unit})")
    if y_unit and ax.get_ylabel():
        ax.set_ylabel(f"{ax.get_ylabel()} ({y_unit})")
    ax.grid(alpha=style["grid_alpha"])
    fig.tight_layout()

    output_dir = root / str(output["directory"])
    source_dir = root / str(output["source_directory"])
    output_dir.mkdir(parents=True, exist_ok=True)
    source_dir.mkdir(parents=True, exist_ok=True)
    png = output_dir / f"{figure_id}.{output['raster_format']}"
    vector = output_dir / f"{figure_id}.{output['vector_format']}"
    source = source_dir / f"{figure_id}.csv"
    fig.savefig(png, dpi=int(style["dpi"]), bbox_inches="tight")
    fig.savefig(vector, bbox_inches="tight")
    plt.close(fig)
    shutil.copyfile(input_csv, source)
    outputs = [png, vector, source]
    if register:
        register_figure(root, {
            "figure_id": figure_id,
            "claim": "",
            "claim_id": "",
            "source_script": relative(Path(__file__), root),
            "script": relative(Path(__file__), root),
            "source_data": relative(source, root),
            "input_data": relative(input_csv, root),
            "output_file": relative(png, root),
            "caption": caption,
            "status": "draft",
            "figure_type": figure_type,
            "x_unit": x_unit,
            "y_unit": y_unit,
            "dpi": str(style["dpi"]),
        })
    return outputs


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate reproducible CUMCM figures and register provenance.")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--figure-id", required=True)
    parser.add_argument("--type", required=True, choices=sorted(SUPPORTED_TYPES))
    parser.add_argument("--x")
    parser.add_argument("--y")
    parser.add_argument("--series", help="Comma-separated y columns, or heatmap columns")
    parser.add_argument("--caption", required=True)
    parser.add_argument("--title", default="")
    parser.add_argument("--x-unit", default="")
    parser.add_argument("--y-unit", default="")
    parser.add_argument("--no-register", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    input_csv = args.input if args.input.is_absolute() else root / args.input
    try:
        outputs = generate(root, input_csv, args.figure_id, args.type, args.x, args.y,
                           args.caption, args.x_unit, args.y_unit, args.series,
                           args.title, not args.no_register)
    except (OSError, RuntimeError, ValueError) as exc:
        parser.exit(2, f"ERROR: {exc}\n")
    for path in outputs:
        print(relative(path, root))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
