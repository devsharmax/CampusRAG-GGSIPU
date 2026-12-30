"""Measure exact row recovery from a synthetic raster and optional local USAR page 11."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
import os
import pymupdf as fitz
from PIL import Image
from campus.ingest import extract
from campus.grid import rapid_words

EXPECTED = dict(
    code="ARD403",
    subject="Social Media Analytics",
    date="2026-12-31",
    time="2 pm–5 pm",
    branch="AI&DS",
    batch="2022–2023",
    semester=7,
)


def fixture():
    doc = fitz.open()
    p = doc.new_page(width=880, height=620)
    for y in (60, 90, 120, 280, 420):
        p.draw_line((60, y), (840, y), width=1)
    for x in (60, 200, 360, 520, 680, 840):
        p.draw_line((x, 90 if x in (360, 680) else 60), (x, 420), width=1)
    for x, s in [(221, "10:00 AM TO 01:00 PM"), (545, "02:00 PM TO 05:00 PM")]:
        p.insert_text((x, 79), s)
    for i, s in enumerate(["1st", "3rd", "5th", "7th"]):
        p.insert_text((233 + i * 160, 109), s + " Semester")
    p.insert_text((84, 196), "31.12.2026")
    p.insert_text((84, 214), "(Thursday)")
    p.insert_text((685, 153), "ARD403: Social Media Analytics", fontsize=10)
    p.insert_text((685, 168), "(AIDS) (Batch 2022-2023)", fontsize=10)
    pix = p.get_pixmap(matrix=fitz.Matrix(2.5, 2.5), colorspace=fitz.csGRAY)
    return Image.frombytes("L", (pix.width, pix.height), pix.samples)


def measure(image):
    with TemporaryDirectory() as root:
        path = Path(root) / "scan.pdf"
        doc = fitz.open()
        p = doc.new_page(width=880, height=623.2)
        image.save(path.with_suffix(".png"))
        p.insert_image(
            p.rect, filename=str(path.with_suffix(".png")), keep_proportion=False
        )
        doc.save(path)
        start = perf_counter()
        page = extract(path)[0]
        return dict(
            target_exact=EXPECTED in page["cells"],
            rows=len(page["cells"]),
            seconds=round(perf_counter() - start, 2),
        )


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("--rapid", action="store_true")
    args.add_argument("--usar-page", type=Path)
    opts = args.parse_args()
    sample = Image.open(opts.usar_page).convert("L") if opts.usar_page else fixture()
    for enabled in range(1 + int(opts.rapid)):
        os.environ["CAMPUS_RAPID_OCR"] = str(enabled)
        print("Rapid fallback", bool(enabled), measure(sample), flush=True)
    if opts.rapid:
        words = rapid_words(sample)
        print(
            "RapidOCR tokens",
            len(words),
            "paper code found",
            any("ARD403" in w[3] for w in words),
        )
        if not words:
            raise SystemExit("No OCR output")
