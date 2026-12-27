"""Synthetic retrieval exercise. No university data or external services."""
from collections import Counter
from math import sqrt
import re
import unittest

CARDS = {
    "A": "blue triangle",
    "B": "blue square",
    "C": "green circle",
}


def vector(text):
    return Counter(re.findall(r"\w+", text.casefold()))


def cosine(a, b):
    dot = sum(count * b[word] for word, count in a.items())
    norm_a = sqrt(sum(x*x for x in a.values()))
    norm_b = sqrt(sum(x*x for x in b.values()))
    return dot / (norm_a * norm_b) if norm_a and norm_b else 0.0


def rank(question):
    query = vector(question)
    scores = [(key, cosine(query, vector(body))) for key, body in CARDS.items()]
    return sorted(scores, key=lambda pair: (-pair[1], pair[0]))


def retrieve(question):
    first, second, *_ = rank(question)
    if first[1] == 0:
        return "No lexical evidence"
    if first[1] == second[1]:
        return "Ambiguous match"
    return f"Synthetic card {first[0]}: {CARDS[first[0]]}"


class RetrievalTests(unittest.TestCase):
    def test_match(self):
        self.assertAlmostEqual(rank("BLUE triangle!")[0][1], 1)
        self.assertEqual(retrieve("BLUE triangle!"), "Synthetic card A: blue triangle")

    def test_partial(self):
        self.assertAlmostEqual(rank("triangle")[0][1], 1 / sqrt(2))

    def test_empty(self):
        self.assertEqual(retrieve("?!"), "No lexical evidence")

    def test_tie(self):
        self.assertEqual(retrieve("blue"), "Ambiguous match")

    def test_missing(self):
        for question in ["weather", "azure polygon"]:
            self.assertEqual(retrieve(question), "No lexical evidence")

    def test_length_invariance(self):
        self.assertAlmostEqual(cosine(vector("green"), vector("green green")), 1)


if __name__ == "__main__":
    for query in ["blue triangle", "triangle", "blue", "azure polygon", "weather",
                  "blue triangle price"]:
        print(query, "=>", retrieve(query), round(rank(query)[0][1], 3))
