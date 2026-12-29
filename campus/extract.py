"""Isolated PDF worker. Stdout is a JSON page list for the review queue."""

import contextlib
import csv
import io
import itertools
import json
import re
import subprocess
import sys
from collections import Counter

import pymupdf as fitz


def clean(s):
    return "\n".join(" ".join(t.split()) for t in s.splitlines() if t.strip())


def exam_cells(words, width):
    """Read the four-semester grid only when ruling, day and session agree."""
    import statistics
    from datetime import datetime

    cells = []
    tokens = [
        (
            int(w["left"]),
            int(w["top"]),
            int(w["width"]),
            int(w["height"]),
            float(w["conf"]),
            w["text"].strip(),
        )
        for w in words
    ]
    headers = sorted(t for t in tokens if t[-1].lower() == "semester" and t[4] >= 85)
    if len(headers) != 4 or headers[-1][1] - headers[0][1] > width * 0.04:
        return []
    slope = (headers[-1][1] - headers[0][1]) / (headers[-1][0] - headers[0][0] or 1)
    if abs(slope) > 0.04:
        return []

    def y(w):
        return w[1] + w[3] / 2 - slope * (w[0] + w[2] / 2)

    spacing = statistics.median(b[0] - a[0] for a, b in itertools.pairwise(headers))
    if not width * 0.14 < spacing < width * 0.24:
        return []
    centres = [w[0] + w[2] * 0.34 for w in headers]
    if any(
        abs(b - a - spacing) > spacing * 0.13 for a, b in itertools.pairwise(centres)
    ):
        return []
    header_y = y(headers[0])
    times = [
        w
        for w in tokens
        if header_y - spacing * 0.25 < y(w) < header_y - spacing * 0.05
        and w[4] > 82
        and w[5]
    ]
    times = " ".join(t[5] for t in sorted(times)).upper()
    if not re.search(r"10:00 AM TO 0?1:00 PM.*0?2:00 PM TO 0?5:00 PM", times):
        return []
    lines = sorted(
        y(w) for w in tokens if w[2] > width * 0.76 and not w[-1] and y(w) > header_y
    )
    for col, header in enumerate(headers):
        ordinals = [
            w
            for w in tokens
            if 0 < header[0] - w[0] < spacing * 0.14
            and abs(y(w) - y(header)) < spacing * 0.04
            and w[4] >= 60
        ]
        if not any(
            re.fullmatch(str(1 + 2 * col) + r"(?:st|rd|th)?", w[-1], re.IGNORECASE)
            for w in ordinals
        ):
            continue
        for top, bottom in itertools.pairwise(lines):
            row = [w for w in tokens if top + 2 < y(w) < bottom - 2 and w[-1]]
            left = [w for w in row if w[0] < centres[0] - spacing * 0.55]
            dates = [
                w
                for w in left
                if re.fullmatch(r"\d{2}\.\d{2}\.20\d\d", w[5]) and w[4] > 35
            ]
            if len(dates) != 1:
                continue
            try:
                day = datetime.strptime(dates[0][5], "%d.%m.%Y")
            except ValueError:
                continue
            if not any(
                w[4] >= 80 and w[5].strip("()") == day.strftime("%A") for w in left
            ):
                continue
            words_in = [
                w for w in row if abs(w[0] + w[2] / 2 - centres[col]) < spacing * 0.49
            ]
            groups = []
            for w in sorted(words_in, key=y):
                if not groups or abs(y(groups[-1][0]) - y(w)) > spacing * 0.035:
                    groups.append([])
                groups[-1].append(w)
            runs = []
            for line in groups:
                line.sort()
                if re.fullmatch(r"[A-Z]{2,6}\d{3}[A-Z]?:", line[0][-1]):
                    runs.append([])
                if runs:
                    runs[-1].extend(line)
            for run in runs:
                if (
                    min(w[4] for w in run) < 74
                    or statistics.mean(w[4] for w in run) < 90
                ):
                    continue
                m = re.fullmatch(
                    r"([A-Z]{2,6}\d{3}[A-Z]?): ([A-Za-z0-9 +&.,-]{3,100}) \((CSE|IT|ECE|EE|CE|BT|CSE-AI|CSE-DS)\) \(Batch (20\d\d)\)",
                    " ".join(w[-1] for w in run),
                )
                if not m:
                    continue
                code, subject, branch, batch = m.groups()
                cells.append(
                    {
                        "date": day.date().isoformat(),
                        "time": "10 am–1 pm" if col < 2 else "2 pm–5 pm",
                        "semester": 1 + col * 2,
                        "code": code,
                        "subject": subject,
                        "branch": branch,
                        "batch": batch,
                    }
                )
    return cells


def pages(path):
    out = []
    with fitz.open(path, filetype="pdf") as doc:
        if doc.needs_pass or not 1 <= len(doc) <= 35:
            raise ValueError("Encrypted or oversized PDF")
        for n, page in enumerate(doc):
            body = clean(page.get_text(sort=True))
            ocr = len(re.sub(r"\W", "", body)) < 70
            cells = []
            tables = []
            confidence = 100
            if ocr:
                factor = min(2.5, 2200 / max(page.rect.width, page.rect.height))
                pix = page.get_pixmap(
                    matrix=fitz.Matrix(factor, factor), colorspace=fitz.csGRAY
                )
                tsv = subprocess.run(
                    ["tesseract", "stdin", "stdout", "-l", "eng", "tsv"],
                    input=pix.tobytes("png"),
                    capture_output=True,
                    timeout=28,
                    check=True,
                ).stdout.decode()
                lines = {}
                scores = []
                word_boxes = []
                for word in csv.DictReader(
                    io.StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE
                ):
                    if word["level"] != "5" or not word["text"]:
                        continue
                    word_boxes.append(word)
                    key = (word["block_num"], word["par_num"], word["line_num"])
                    lines.setdefault(key, []).append(word["text"])
                    scores.append(float(word["conf"]))
                cells = exam_cells(word_boxes, pix.width)
                confidence = round(sum(scores) / max(1, len(scores)), 1)
                body = clean("\n".join(" ".join(words) for words in lines.values()))
            else:
                try:
                    tables = [t.extract() for t in page.find_tables().tables]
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

        resource.setrlimit(resource.RLIMIT_AS, (1500000000, 1500000000))
        resource.setrlimit(resource.RLIMIT_CPU, (55, 60))
    fitz.TOOLS.mupdf_display_errors(False)
    fitz.TOOLS.mupdf_display_warnings(False)
    with contextlib.redirect_stdout(sys.stderr):
        result = pages(sys.argv[1])
    print(json.dumps(result))
