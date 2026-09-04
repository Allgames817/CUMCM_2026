from __future__ import annotations

import csv
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path


REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

from plot_lint import lint_figures  # noqa: E402


def write_png(path: Path, width: int = 10, height: int = 10, dpi: int = 72) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    raw = b"".join(b"\x00" + b"\x00\x00\x00" * width for _ in range(height))
    ppm = round(dpi / 0.0254)
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"pHYs", struct.pack(">IIB", ppm, ppm, 1))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


class PlotLintTests(unittest.TestCase):
    def test_detects_required_figure_defects(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "paper").mkdir()
            (root / "figures").mkdir()
            (root / "paper" / "paper.md").write_text("# Results\nNo registered figure is cited.\n", encoding="utf-8")
            (root / "src").mkdir()
            (root / "src" / "plot.py").write_text("# source\n", encoding="utf-8")
            (root / "data").mkdir()
            (root / "data" / "source.csv").write_text("x,y\n1,2\n", encoding="utf-8")
            write_png(root / "figures" / "bad name.png")
            write_png(root / "figures" / "orphan.png")
            fields = [
                "figure_id", "caption", "source_script", "source_data",
                "output_file", "x_unit", "y_unit", "status",
            ]
            with (root / "paper" / "figure_registry.csv").open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=fields)
                writer.writeheader()
                writer.writerow({
                    "figure_id": "F1", "caption": "", "source_script": "src/plot.py",
                    "source_data": "data/source.csv", "output_file": "figures/bad name.png",
                    "status": "final",
                })
                writer.writerow({
                    "figure_id": "F1", "caption": "dimensionless diagnostic", "source_script": "missing.py",
                    "source_data": "missing.csv", "output_file": "figures/bad name.png",
                    "status": "final",
                })
            codes = {item["code"] for item in lint_figures(root)}
            self.assertTrue({
                "FIGURE_UNIT_MISSING", "FIGURE_CAPTION_MISSING", "FIGURE_SOURCE_SCRIPT_MISSING",
                "FIGURE_SOURCE_DATA_MISSING", "FIGURE_DUPLICATE", "FIGURE_ORPHAN",
                "FIGURE_UNREFERENCED", "FIGURE_LOW_RESOLUTION", "FIGURE_FILENAME_INVALID",
            }.issubset(codes))


if __name__ == "__main__":
    unittest.main()
