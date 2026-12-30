import re

BRANCH = {"AIDS": "AI&DS", "AIML": "AI&ML", "A&R": "AR"}


def batch_value(raw):
    years = re.split(r"\s*[-–]\s*", raw.strip())
    if len(years) > 2 or not all(re.fullmatch("20[0-9]{2}", y) for y in years):
        return None
    if len(years) == 2 and not 0 < int(years[1]) - int(years[0]) <= 6:
        return None
    return "–".join(years)
