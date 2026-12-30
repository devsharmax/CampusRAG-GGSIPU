import re

BRANCH = {"AIDS": "AI&DS", "AIML": "AI&ML", "A&R": "AR"}


def batch_value(raw):
    raw = re.sub(r"^batch\s+", "", raw.strip(), flags=re.I)
    if "," in raw or "&" in raw:
        listed = re.split(r"\s*[,&]\s*", raw)
        if (
            2 <= len(listed) <= 7
            and len(set(listed)) == len(listed)
            and all(re.fullmatch(r"20[0-9]{2}", y) for y in listed)
        ):
            return ", ".join(listed)
        return None
    raw = re.sub(r"\s+to\s+", "-", raw, flags=re.I)
    if re.fullmatch(r"20\d{2}[-–]\d{2}", raw):
        raw = raw[:5] + "20" + raw[-2:]
    years = re.split(r"\s*[-–]\s*", raw.strip())
    if len(years) > 2 or not all(re.fullmatch("20[0-9]{2}", y) for y in years):
        return None
    if len(years) == 2 and not 0 < int(years[1]) - int(years[0]) <= 6:
        return None
    return "–".join(years)
