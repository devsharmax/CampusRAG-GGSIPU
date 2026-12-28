"""Isolated PDF worker. Stdout is a JSON page list for the review queue."""

import contextlib
import csv
import io
import json
import re
import subprocess
import sys
from collections import Counter

import pymupdf as fitz


def clean(s):
    return "\n".join(" ".join(t.split()) for t in s.splitlines() if t.strip())


def pages(path):
    out = []
    with fitz.open(path, filetype="pdf") as doc:
        if doc.needs_pass or not 1 <= len(doc) <= 35:
            raise ValueError("Encrypted or oversized PDF")
        for n, page in enumerate(doc):
            body = clean(page.get_text(sort=True))
            ocr = len(re.sub(r"\W", "", body)) < 70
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
                for word in csv.DictReader(
                    io.StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE
                ):
                    if word["level"] != "5" or not word["text"]:
                        continue
                    key = (word["block_num"], word["par_num"], word["line_num"])
                    lines.setdefault(key, []).append(word["text"])
                    scores.append(float(word["conf"]))
                confidence = round(sum(scores) / max(1, len(scores)), 1)
                body = clean("\n".join(" ".join(words) for words in lines.values()))
            else:
                try:
                    tables = [t.extract() for t in page.find_tables().tables]
                except (ValueError, RuntimeError):
                    pass
            dates = re.findall(r"\b\d{1,2}[-./]\d{1,2}[-./]\d{2,4}\b", body)
            out.append(
                dict(
                    page=n + 1,
                    text=body[:20000],
                    ocr=ocr,
                    confidence=confidence,
                    tables=tables,
                    dates=dates,
                )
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
