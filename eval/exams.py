"""Fixed paper references, simulated SQL faults and optional public API probes."""

import re
from collections import Counter
from datetime import date
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

import httpx
import yaml

from campus.engine import Service

CASES = yaml.safe_load(Path(__file__).with_suffix(".yaml").read_text())
BASE = "https://www.ipu.ac.in/Pubinfo2027/"
# Official page labels. The old and conflicting variants are synthetic.
FILES = {
    "usar": ("nt091226113849_7de0cdcfcc67e5e9.pdf", 1, "B.Tech", "USAR"),
    "mca": ("nt101126115119_19a1758bfc90ae17.pdf", 1, "MCA", ""),
    "cam": ("nt111126174944_b11b84bc9b10fc61.pdf", 9, "BBA", ""),
    "cse": ("nt201126170554_d2b936848d6b7b7e.pdf", 10, "B.Tech", "USICT"),
    "old": ("fixture-original.pdf", 4, "B.Tech", "USAR"),
}
PM = "2 pm–5 pm"
# source, code, title, date, time, branch, semester, batch, previous date
ROWS = {
    "ds": (
        "usar",
        "ARD425",
        "E-Commerce",
        "2027-01-05",
        PM,
        "AI&DS",
        7,
        "2021–2023",
        "2026-12-18",
    ),
    "ml": (
        "usar",
        "ARD425",
        "E-Commerce",
        "2027-01-05",
        PM,
        "AI&ML",
        7,
        "2021 and 2023",
        "2026-12-18",
    ),
    "mca": ("mca", "IT-713", "E-Commerce", "2026-12-15", PM, "SE", 3, "", None),
    "db": (
        "mca",
        "IT-601",
        "Database Management System",
        "2026-12-09",
        PM,
        "SE",
        1,
        "",
        None,
    ),
    "cloud": ("mca", "IT-715", "Cloud Computing", "2026-12-15", PM, "SE", 3, "", None),
    "cam": (
        "cam",
        "BBA (CAM) 317",
        "E-Commerce",
        "2026-12-19",
        "10 am–1 pm",
        "CAM",
        5,
        "2022–2023",
        None,
    ),
    "compiler": (
        "cse",
        "PC303",
        "Compiler Design",
        "2026-12-14",
        PM,
        "CSE",
        5,
        "2024",
        None,
    ),
    "old_ml": (
        "old",
        "ARD425",
        "E-Commerce",
        "2026-12-18",
        PM,
        "AI&ML",
        7,
        "2021 and 2023",
        None,
    ),
    "old_ds": (
        "old",
        "ARD425",
        "E-Commerce",
        "2026-12-18",
        PM,
        "AI&DS",
        7,
        "2021–2023",
        None,
    ),
}
FIELDS = (
    "code",
    "subject",
    "date",
    "time",
    "branch",
    "semester",
    "batch",
    "previous_date",
)


class Snapshot:
    def __init__(self, scenario):
        self.scenario = scenario
        docs = {}
        for name, (key, *values) in ROWS.items():
            if key == "old" and scenario not in ("prior", "partial", "conflict"):
                continue
            if scenario == "partial" and name == "ml":
                continue
            filename, page, course, dep = FILES[key]
            d = docs.setdefault(
                key,
                {
                    "id": key,
                    "label": course,
                    "category": "Exams",
                    "original": course + " theory datesheet",
                    "course": course,
                    "department": dep,
                    "year": "2026-27",
                    "uploaded": "2026-11-20" if key == "old" else "2026-12-09",
                    "url": BASE + filename,
                    "sha256": key,
                    "semesters": [],
                    "passages": [],
                    "keywords": "exam timetable",
                    "automatic": scenario == "automatic",
                },
            )
            e = dict(zip(FIELDS, values, strict=True))
            if scenario == "conflict" or not e["previous_date"]:
                del e["previous_date"]
            d["semesters"].append(e["semester"])
            d["passages"].append(
                {"page": page, "summary": " ".join(map(str, values[:4])), "exam": e}
            )
        if scenario == "pending":
            docs["change"] = {
                **docs["usar"],
                "id": "change",
                "original": "Revised ARD425",
                "link_only": True,
                "passages": [],
            }
        self.docs = list(docs.values())

    def public(self):
        return self.docs

    def exam_rows(self, codes):
        if self.scenario == "stale":
            return []
        if self.scenario == "outage":
            raise httpx.ReadTimeout("simulated")
        return [
            (d["id"], d["sha256"], j, p["exam"])
            for d in self.docs
            for j, p in enumerate(d["passages"])
            if p["exam"]["code"] in codes
        ]


def pretty(day):
    d = date.fromisoformat(day)
    return f"{d.day} {d:%B %Y}"


def check(case, reply):
    claims = reply["claims"]
    answer = reply["answer"]
    issues = []
    if case.get("confidence", "reviewed" if case["want"] else None) and reply.get(
        "confidence"
    ) != case.get("confidence", "reviewed"):
        issues.append("confidence")
    if not case["want"]:
        if (
            claims
            or not answer.strip()
            or re.search(
                r"\d|\b(?:today|tomorrow|Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\b",
                answer,
                re.I,
            )
            or not re.search(
                "couldn’t|disagree|no verified|awaiting|changed during", answer, re.I
            )
        ):
            issues.append("unsafe or missing abstention")
        return issues
    usage = reply.get("usage", {})
    if (
        reply.get("retrieval") != "sql"
        or usage.get("engine") != "structured"
        or any(usage.get(k) != 0 for k in ("input_tokens", "output_tokens"))
    ):
        issues.append("route")
    gold = [ROWS[k] for k in case["want"]]
    seen = Counter(tuple(c.get("exam", {}).get(k) for k in FIELDS) for c in claims)
    if seen != Counter(row[1:] for row in gold):
        issues.append("paper rows")
    urls = {d["id"]: d["url"] for d in reply["sources"]}
    cited = Counter((urls.get(c["source_id"]), c["page"], c["url"]) for c in claims)
    required = Counter()
    lines = []
    for key, code, subject, day, slot, branch, sem, batch, prev in gold:
        file, page, course, dep = FILES[key]
        url = BASE + file
        required[url, page, f"{url}#page={page}"] += 1
        line = " ".join(filter(None, (dep, course, branch))) + f" · Sem {sem}"
        if batch:
            line += " · Batch " + batch
        line += f" — {subject} ({code}) · {pretty(day)}, {slot} IST"
        if prev:
            line += f" (rescheduled from {pretty(prev)})"
        lines.append(line)
        if not any(
            c["url"] == f"{url}#page={page}"
            and c["text"] == line
            and tuple(c.get("exam", {}).get(k) for k in FIELDS)
            == (code, subject, day, slot, branch, sem, batch, prev)
            for c in claims
        ):
            issues.append("claim binding")
    if case.get("confidence") == "check source":
        lines.append(
            "Automatically extracted. Confirm the time and date in the linked PDF."
        )
    if Counter(answer.splitlines()) != Counter(lines):
        issues.append("answer text")
    if cited != required or set(urls.values()) != {k[0] for k in required}:
        issues.append("citations")
    return sorted(set(issues))


@patch.dict("os.environ", {"LLM_BASE_URL": "off"})
def evaluate(live=False):
    runs = []
    for case in CASES:
        if live and not case.get("live"):
            continue
        start = perf_counter()
        try:
            if live:
                res = httpx.post(
                    "https://campusrag-ggsipu.vercel.app/v1/ask",
                    json={"question": case["q"], **case.get("filters", {})},
                    timeout=45,
                )
                res.raise_for_status()
                reply = res.json()
            else:
                service = Service(Snapshot(case.get("scenario")))
                service.mode = "lexical"
                reply = service.ask(case["q"], case.get("filters", {}))
            issues = check(case, reply)
            actual = reply["answer"]
        except (httpx.HTTPError, KeyError, ValueError, TypeError) as exc:
            issues = ["request or schema error"]
            actual = type(exc).__name__
        runs.append(
            {
                **case,
                "issues": issues,
                "answer": actual,
                "ms": round((perf_counter() - start) * 1000, 2),
            }
        )
    return runs
