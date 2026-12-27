"""Small, auditable search index. All facts live in reviewed passages."""
from pathlib import Path
import json
import math
import re
from collections import Counter

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data'
NOTICES = json.loads((DATA / 'notices.json').read_text(encoding='utf-8'))
CONFIG = json.loads((DATA / 'search.json').read_text(encoding='utf-8'))
STOP = set(CONFIG['ignore'].split())


def tokenize(text):
    text = text.lower()
    for term, pattern in CONFIG['terms'].items():
        text = re.sub(r'\b(?:' + pattern + r')\b', term, text)
    return [t for t in re.findall('[a-z0-9]+', text) if t not in STOP]


def build_index(records):
    counts = {}
    for doc in records:
        words = [doc['label'], doc['keywords'], *(p['summary'] for p in doc['passages'])]
        counts[doc['id']] = Counter(tokenize(' '.join(words)))
    # Precompute BM25 term contributions for each document.
    n = len(counts)
    df = Counter(t for c in counts.values() for t in c)
    mean = sum(c.total() for c in counts.values()) / n
    weights = {}
    for key, c in counts.items():
        norm = 1.5 * (0.25 + 0.75 * c.total() / mean)
        weights[key] = {
            t: round(math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5)) *
                     (freq * 2.5) / (freq + norm), 6)
            for t, freq in c.items()
        }
    return weights


INDEX = build_index(NOTICES)


def retrieve(question, category='All'):
    terms = set(tokenize(question))
    if terms.intersection(CONFIG['live'].split()):
        return []
    required = terms.intersection(CONFIG['require'].split())
    required.update(t for t in terms if re.search(r'\d', t))
    ranked = []
    for d in NOTICES:
        if category not in ('All', d['category']):
            continue
        k = d['id']
        weights = INDEX[k]
        if not terms.intersection(CONFIG['topics'][k].split()):
            continue
        if not required.issubset(weights):
            continue
        score = sum(weights.get(t, 0) for t in terms)
        if score:
            ranked.append((score, d))
    return [d for _, d in sorted(ranked, key=lambda r: -r[0])[:2]]


if __name__ == '__main__':
    print(json.dumps(INDEX))
