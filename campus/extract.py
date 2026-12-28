"""Isolated PDF worker. Stdout is a JSON page list for the review queue."""

import contextlib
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
            if ocr:
                factor = min(2.5, 2200 / max(page.rect.width, page.rect.height))
                pix = page.get_pixmap(
                    matrix=fitz.Matrix(factor, factor), colorspace=fitz.csGRAY
                )
                body = clean(
                    subprocess.run(
                        ["tesseract", "stdin", "stdout", "-l", "eng"],
                        input=pix.tobytes("png"),
                        capture_output=True,
                        timeout=28,
                        check=True,
                    ).stdout.decode()
                )
            else:
                try:
                    tables = [t.extract() for t in page.find_tables().tables]
                except (ValueError, RuntimeError):
                    pass
            dates = re.findall(r"\b\d{1,2}[-./]\d{1,2}[-./]\d{2,4}\b", body)
            out.append(
                dict(page=n + 1, text=body[:20000], ocr=ocr, tables=tables, dates=dates)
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
