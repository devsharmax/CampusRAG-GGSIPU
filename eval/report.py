"""Render a portable local report. All external text is escaped before insertion."""

import json
import math
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from statistics import median

from .exams import FILES, ROWS


def summary(rows):
    if not rows:
        return None
    times = sorted(x["ms"] for x in rows)
    return {
        "passed": sum(not x["issues"] for x in rows),
        "total": len(rows),
        "p50_ms": round(median(times), 2),
        "p95_ms": times[math.ceil(len(times) * 0.95) - 1],
    }


def reference(r):
    if "expected" in r:
        return r["expected"]
    if not r["want"]:
        return "Withhold the date · " + r.get("confidence", "unsupported")
    rows = []
    for key in r["want"]:
        source, code, title, day, time, branch, semester, batch, previous = ROWS[key]
        rows.append(
            " · ".join(
                filter(
                    None,
                    [
                        code,
                        title,
                        branch,
                        "Sem " + str(semester),
                        batch,
                        day,
                        time,
                        "p. " + str(FILES[source][1]),
                        "replaces " + previous if previous else "",
                    ],
                )
            )
        )
    return "\n".join(rows)


def render(report):
    stats = report["summary"]

    def card(title, obj, detail):
        value = f"{obj['passed']}/{obj['total']}" if obj else "Off"
        return f"<section>{title}<b>{value}</b><small>{detail}</small></section>"

    cards = (
        card("Local checks", stats["local"], "All development cases")
        + card("Exam answers", stats["exam"], "Includes safe refusals")
        + card("Live API", stats["live"], "Separate repeat checks")
        + card("Abstention", stats["negative"], "Includes timetable conflicts")
    )
    ranking = ""
    for mode, metrics in report["ranking"].items():
        ranking += f"<tr><td>{escape(mode.title())}</td>"
        for metric in ["top1", "recall@5", "MRR", "NDCG@5", "median_ms"]:
            v = metrics[metric]
            ranking += (
                f"<td>{v:.1%}</td>"
                if metric in ("top1", "recall@5")
                else f"<td>{v:.3f}</td>"
            )
        ranking += "</tr>"
    rows = ""
    for source in ["checks", "live"]:
        for r in report[source]:
            status = "Fail" if r["issues"] else "Pass"
            extra = " · ".join(
                filter(None, [r.get("scenario"), str(r.get("filters", ""))])
            )
            rows += f"""<details data-origin="{source}" data-result="{status}"><summary><span class="{status}">{status}</span><span>{escape(r["q"])}<small>{"Live" if source == "live" else "Local"} · {escape(r["group"])} {escape(extra)}</small></span><small>{r["ms"]:,.1f} ms</small></summary><div class="body"><strong>{escape(", ".join(r["issues"]))}</strong><h3>Expected</h3><p>{escape(reference(r))}</p><h3>Returned</h3><p>{escape(r["answer"])}</p></div></details>"""
    template = Path(__file__).with_name("report.template").read_text()
    return (
        template.replace("@TIME@", report["utc"])
        .replace("@CARDS@", cards)
        .replace("@RANK@", ranking)
        .replace("@ROWS@", rows)
    )


def save(report, folder):
    local = report["checks"]
    if not local or not any("want" in r for r in local):
        raise ValueError("Missing evaluation cases")
    report["utc"] = datetime.now(timezone.utc).strftime("%d %b %Y · %H:%M UTC")
    report["summary"] = {
        "local": summary(local),
        "exam": summary([x for x in local if "want" in x]),
        "live": summary(report["live"]),
        "negative": summary(
            [
                x
                for x in local
                if x.get("want") == [] or x["group"] == "Unsupported question"
            ]
        ),
    }
    problems = [x["q"] for x in local + report["live"] if x["issues"]]
    if report["policy"]["temporal_case_hit"] != 1:
        problems.append("Temporal queries")
    if report["ranking"]["hybrid"]["recall@5"] < 0.95:
        problems.append("Hybrid recall@5 below 95%")
    report["failures"] = problems
    (folder / "results.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    )
    (folder / "report.html").write_text(render(report))
    print(json.dumps(report["summary"], indent=2))
    print("Failed checks", problems)
    return int(bool(problems))
