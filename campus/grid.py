"""Geometry for ruled university timetables. Missing evidence means no row."""

import re
from datetime import datetime
from statistics import mean
from functools import lru_cache

import numpy as np
from PIL import Image

if __package__:
    from .batches import BRANCH, batch_value
else:
    from batches import BRANCH, batch_value
ENTRY = re.compile(
    r"([A-Z]{2,6}\d{3}[A-Z]?)\s*:\s*([A-Za-z0-9 +&.,/-]{3,100}?)\s*"
    r"\(([A-Z][A-Z&-]{1,11})\)\s*\(Batch\s+(20\d\d(?:\s*(?:[-–,&]|to)\s*(?:20)?\d\d){0,6})\)"
    r"(?:\s*\((Reappear)\))?"
)


def deskew(image):
    if image.width < image.height or image.width < 750:
        return image, []
    small = image.resize((1100, round(image.height * 1100 / image.width)))

    def strength(angle):
        ink = np.asarray(small.rotate(angle, fillcolor=255)) < 190
        return np.max(ink.sum(1))

    best = max(range(-40, 41), key=lambda i: strength(i / 20))
    if strength(best / 20) < 480:
        return image, []
    small = small.rotate(best / 20, fillcolor=255)
    marks = np.flatnonzero((np.asarray(small) < 190).sum(1) > 480)
    lines = [
        round(float(g.mean()) * image.width / 1100)
        for g in np.split(marks, np.where(np.diff(marks) > 4)[0] + 1)
        if len(g)
    ]
    return small.resize(image.size), lines


def grid_rows(words, width, lines):
    # (x centre, y centre, confidence 0..100, text)
    heads = sorted(w for w in words if w[3].lower() == "semester")
    if (
        len(heads) != 4
        or max(w[1] for w in heads) - min(w[1] for w in heads) > width * 0.015
    ):
        return []
    spacing = (heads[-1][0] - heads[0][0]) / 3
    if not width * 0.14 < spacing < width * 0.24 or any(
        abs(b[0] - a[0] - spacing) > spacing * 0.15 for a, b in zip(heads, heads[1:])
    ):
        return []
    header = mean(w[1] for w in heads)
    timewords = [
        w
        for w in words
        if header - spacing * 0.25 < w[1] < header - spacing * 0.05 and w[2] > 82
    ]
    # Validate each session independently, so an unreadable morning time
    # cannot suppress the afternoon or assign it to the wrong columns.
    split = (heads[1][0] + heads[2][0]) / 2
    morning = " ".join(w[3] for w in sorted(timewords) if w[0] < split).upper()
    afternoon = " ".join(w[3] for w in sorted(timewords) if w[0] > split).upper()
    sessions = (
        re.search(r"\b10:00 AM TO 0?1:00 PM\b", morning),
        re.search(r"\b0?2:00 PM TO 0?5:00 PM\b", afternoon),
    )
    if not any(sessions):
        return []
    boundaries = [y for y in lines if y > header]
    ordinals = [
        [
            s.rstrip('°*”®%‘’"¢™')
            for u, v, score, s in words
            if 0 < x - u < spacing * 0.26
            and abs(v - y) < spacing * 0.05
            and s[:1].isdigit()
        ]
        for x, y, _, _ in heads
    ]
    numbers = [
        [re.sub(r"(?:st|nd|rd|th)$", "", s.lower()) for s in col] for col in ordinals
    ]
    even = numbers == [["2"], ["4"], ["6"], ["8"]]
    sequence = even or numbers == [["1"], ["3"], ["5"], ["7"]]
    result = []
    for top, bottom in zip(boundaries, boundaries[1:]):
        row = [w for w in words if top + 2 < w[1] < bottom - 2]
        left = [w for w in row if w[0] < heads[0][0] - spacing * 0.6]
        dates = [w[3] for w in left if re.fullmatch(r"\d{2}\.\d{2}\.20\d\d", w[3])]
        if len(dates) != 1 or not any(w[3] == dates[0] and w[2] >= 70 for w in left):
            continue
        try:
            day = datetime.strptime(dates[0], "%d.%m.%Y")
        except ValueError:
            continue
        if not any(
            w[2] >= 80 and w[3].strip("(){}[]") == day.strftime("%A") for w in left
        ):
            continue
        for col, (x, y, conf, _) in enumerate(heads):
            if not sessions[col // 2]:
                continue
            sem = (2 if even else 1) + 2 * col
            if (
                conf < 85
                or not sequence
                and not any(
                    0 < x - u < spacing * 0.26
                    and abs(v - y) < spacing * 0.05
                    and score >= 60
                    and re.fullmatch(str(sem) + r"(?:st|rd|th)?", s, re.I)
                    for u, v, score, s in words
                )
            ):
                continue
            groups = []
            for w in sorted(row, key=lambda w: w[1]):
                if not -0.58 * spacing < w[0] - x < 0.45 * spacing:
                    continue
                if not groups or w[1] - groups[-1][0][1] > 0.035 * spacing:
                    groups.append([])
                groups[-1].append(w)
            runs = []
            for group in groups:
                group.sort()
                if re.fullmatch(r"[A-Z]{2,6}\d{3}[A-Z]?[:;]?", group[0][3]):
                    runs.append([])
                if runs:
                    runs[-1].extend(group)
            for run in runs:
                scores = [w[2] for w in run if w[3] != ":"]
                if min(scores) < 74 or mean(scores) < 90:
                    continue
                match = ENTRY.fullmatch(" ".join(w[3] for w in run))
                if not match:
                    continue
                code, title, branch, batch, reappear = match.groups()
                batch = batch_value(batch)
                if batch:
                    result.append(
                        dict(
                            date=day.date().isoformat(),
                            time="10 am–1 pm" if col < 2 else "2 pm–5 pm",
                            semester=sem,
                            code=code,
                            subject=title.strip(),
                            branch=BRANCH.get(branch, branch),
                            batch=batch + (" (Reappear)" if reappear else ""),
                        )
                    )
    return result


@lru_cache(maxsize=1)
def rapid_engine():
    from rapidocr_onnxruntime import RapidOCR

    return RapidOCR(intra_op_num_threads=1, inter_op_num_threads=1)


def rapid_words(image):
    rows, _ = rapid_engine()(np.asarray(image.convert("RGB")))
    words = []
    for box, s, confidence in rows or []:
        x, y = np.mean(box, axis=0)
        left = min(p[0] for p in box)
        scale = (max(p[0] for p in box) - left) / max(len(s), 1)
        for token in re.finditer(r"\S+", s):
            words.append(
                (
                    float(left + scale * (token.start() + token.end()) / 2),
                    float(y),
                    float(confidence) * 100,
                    token[0],
                )
            )
    return words
