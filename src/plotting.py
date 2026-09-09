"""Configurable figure export helpers. Do not invent numeric values here."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_STYLE = {
    "font_family": "sans-serif",
    "font_size": 10,
    "figure_width_in": 5.5,
    "figure_height_in": 3.8,
    "dpi": 300,
    "vector_formats": ["pdf", "svg"],
    "raster_formats": ["png"],
    "filename_pattern": "{figure_id}_{purpose}",
}


def load_style(root: Path = ROOT) -> dict:
    path = root / "configs" / "plotting.json"
    if not path.is_file():
        return dict(DEFAULT_STYLE)
    data = json.loads(path.read_text(encoding="utf-8"))
    style = dict(DEFAULT_STYLE)
    style.update(data)
    return style


def figure_name(figure_id: str, purpose: str, suffix: str, style: dict | None = None) -> str:
    pattern = (style or load_style())["filename_pattern"]
    stem = pattern.format(figure_id=figure_id, purpose=purpose.replace(" ", "-"))
    return f"{stem}.{suffix.lstrip('.')}"


def apply_style(figure, style: dict | None = None):
    """Apply typography and size if matplotlib is available."""
    cfg = style or load_style()
    figure.set_size_inches(cfg["figure_width_in"], cfg["figure_height_in"])
    try:
        import matplotlib.pyplot as plt
    except ImportError as exc:
        raise RuntimeError("matplotlib is optional and is not installed in this environment") from exc
    plt.rcParams.update({
        "font.family": cfg["font_family"],
        "font.size": cfg["font_size"],
        "axes.labelsize": cfg["font_size"],
        "legend.fontsize": cfg["font_size"],
        "figure.dpi": cfg["dpi"],
        "savefig.dpi": cfg["dpi"],
    })
    return figure


def save_figure(figure, dest: Path, style: dict | None = None) -> list[Path]:
    cfg = style or load_style()
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    written = []
    formats = list(cfg.get("vector_formats", [])) + list(cfg.get("raster_formats", []))
    for suffix in formats:
        path = dest.with_suffix("." + suffix.lstrip("."))
        figure.savefig(path, bbox_inches="tight")
        written.append(path)
    return written
