"""Isolated PDF worker. Stdout is a JSON page list for the review queue."""

import contextlib
import csv
import io
import os
import json
import re
import subprocess
import sys
from collections import Counter

import pymupdf as fitz
from PIL import Image

if __package__:
    from .grid import deskew, grid_rows, rapid_words
else:
    # Isolated worker loads only its own sibling module.
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from grid import deskew, grid_rows, rapid_words


def clean(s):
    return "\n".join(" ".join(t.split()) for t in s.splitlines() if t.strip())


def read_words(image, psm):
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    tsv = subprocess.run(
        ["tesseract", "stdin", "stdout", "-l", "eng", "--psm", str(psm), "tsv"],
        input=buf.getvalue(),
        capture_output=True,
        timeout=28,
        check=True,
    ).stdout.decode()
    return csv.DictReader(io.StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE)


def figure_text(page, remaining):
    """OCR large raster regions in otherwise digital notices, within worker limits."""
    items = []
    if not remaining:
        return items, remaining
    for info in page.get_image_info()[:24]:
        box = fitz.Rect(info["bbox"]) & page.rect
        if box.is_empty or box.get_area() < 0.08 * page.rect.get_area():
            continue
        if len(page.get_text("text", clip=box).strip()) > 60:
            continue
        remaining -= 1
        try:
            factor = min(3.0, 1500 / max(box.width, box.height))
            pix = page.get_pixmap(
                clip=box, matrix=fitz.Matrix(factor, factor), colorspace=fitz.csGRAY
            )
            image = Image.frombytes("L", (pix.width, pix.height), pix.samples)
            tokens = [
                w
                for w in read_words(image, 6)
                if w["level"] == "5" and w["text"].strip()
            ]
            if tokens:
                items.append(
                    {
                        "text": " ".join(w["text"] for w in tokens)[:3000],
                        "confidence": round(
                            sum(float(w["conf"]) for w in tokens) / len(tokens), 1
                        ),
                    }
                )
        except (RuntimeError, ValueError, subprocess.SubprocessError):
            pass
        if not remaining:
            break
    return items, remaining


def pages(path):
    out = []
    remaining = 4
    retries = 3 if os.getenv("CAMPUS_RAPID_OCR") == "1" else 0
    with fitz.open(path, filetype="pdf") as doc:
        if doc.needs_pass or not 1 <= len(doc) <= 35:
            raise ValueError("Encrypted or oversized PDF")
        for n, page in enumerate(doc):
            body = clean(page.get_text(sort=True))
            ocr = len(re.sub(r"\W", "", body)) < 70
            figures = []
            cells = []
            tables = []
            confidence = 100
            if ocr:
                factor = min(2.5, 2200 / max(page.rect.width, page.rect.height))
                pix = page.get_pixmap(
                    matrix=fitz.Matrix(factor, factor), colorspace=fitz.csGRAY
                )
                image, rules = deskew(
                    Image.frombytes("L", (pix.width, pix.height), pix.samples)
                )
                lines = {}
                scores = []
                word_boxes = []
                for word in read_words(image, 11 if rules else 3):
                    if word["level"] != "5" or not word["text"]:
                        continue
                    top = int(word["top"])
                    height = int(word["height"])
                    if word["text"].strip() and not any(
                        top < r < top + height for r in rules
                    ):
                        word_boxes.append(
                            (
                                int(word["left"])
                                + min(int(word["width"]) / 2, pix.width * 0.012),
                                top + height / 2,
                                float(word["conf"]),
                                word["text"].strip(),
                            )
                        )
                    key = (word["block_num"], word["par_num"], word["line_num"])
                    lines.setdefault(key, []).append(word["text"])
                    scores.append(float(word["conf"]))
                if len(rules) >= 4 and (
                    sum(w[3].lower() == "semester" for w in word_boxes) != 4
                    or not any(w[3] == "10:00" for w in word_boxes)
                ):
                    for start, end in list(zip(rules, rules[1:]))[:4]:
                        if not pix.width * 0.018 < end - start < pix.width * 0.05:
                            continue
                        offset = round(pix.width * 0.205)
                        band = image.crop(
                            (offset, start + 4, round(pix.width * 0.95), end - 6)
                        )
                        header_words = [
                            (
                                offset + int(w["left"]) + int(w["width"]) / 2,
                                (start + end) / 2,
                                float(w["conf"]),
                                w["text"].strip(),
                            )
                            for w in read_words(band, 7)
                            if w["level"] == "5"
                        ]
                        if any(w[3] == "10:00" for w in header_words) and not any(
                            w[3] == "10:00" for w in word_boxes
                        ):
                            word_boxes.extend(header_words)
                        if sum(w[3].lower() == "semester" for w in header_words) == 4:
                            word_boxes = [
                                w for w in word_boxes if not start < w[1] < end
                            ] + header_words
                            break
                cells = grid_rows(word_boxes, pix.width, rules)
                confidence = round(sum(scores) / max(1, len(scores)), 1)
                body = clean("\n".join(" ".join(words) for words in lines.values()))
                if retries and ((rules and not cells) or confidence < 75):
                    retries -= 1
                    try:
                        extra = rapid_words(image)
                        if not cells and rules:
                            cells = grid_rows(extra, pix.width, rules)
                        if extra and not body.strip():
                            body = " ".join(w[3] for w in extra)
                            confidence = round(sum(w[2] for w in extra) / len(extra), 1)
                    except Exception as error:
                        print(
                            "RapidOCR unavailable",
                            type(error).__name__,
                            file=sys.stderr,
                        )
            else:
                try:
                    tables = [t.extract() for t in page.find_tables().tables]
                except (ValueError, RuntimeError):
                    pass
                try:
                    figures, remaining = figure_text(page, remaining)
                except (ValueError, RuntimeError):
                    pass
            dates = re.findall(r"\b\d{1,2}[-./]\d{1,2}[-./]\d{2,4}\b", body)
            out.append(
                {
                    "page": n + 1,
                    "text": body[:20000],
                    "ocr": ocr,
                    "confidence": confidence,
                    "tables": tables,
                    "figures": figures,
                    "cells": cells,
                    "dates": dates,
                }
            )
    if len(out) > 2:
        lines = [p["text"].splitlines() for p in out]
        common = Counter(x for a in lines for x in set(a[:1] + a[-1:]))
        for p, a in zip(out, lines):
            p["text"] = "\n".join(
                x
                for i, x in enumerate(a)
                if i not in (0, len(a) - 1) or common[x] < len(out)
            )
    return out


if __name__ == "__main__":
    if sys.platform == "linux":
        import resource

        limit = 3500000000 if os.getenv("CAMPUS_RAPID_OCR") == "1" else 1500000000
        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
        resource.setrlimit(resource.RLIMIT_CPU, (55, 60))
    fitz.TOOLS.mupdf_display_errors(False)
    fitz.TOOLS.mupdf_display_warnings(False)
    with contextlib.redirect_stdout(sys.stderr):
        result = pages(sys.argv[1])
    print(json.dumps(result))
