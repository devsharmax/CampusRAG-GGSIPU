"""Read-only catalog adapter for serverless instances without a DB password."""

import os

import httpx


class Reader:
    def __init__(self):
        self.last_run = None
        self.client = httpx.Client(
            base_url=os.environ["SUPABASE_URL"].rstrip("/") + "/rest/v1/",
            headers={"apikey": os.environ["SUPABASE_PUBLISHABLE_KEY"]},
            timeout=10,
        )

    def catalog(self):
        response = self.client.post("rpc/campus_catalog", json={})
        response.raise_for_status()
        return response.json()

    def public(self):
        result = self.catalog()
        self.last_run = result["last"]
        return result["documents"]

    def last(self):
        return self.last_run

    @property
    def semantic_enabled(self):
        return bool(os.getenv("CAMPUS_SEARCH_TOKEN"))

    def semantic(self, question):
        if not self.semantic_enabled:
            return {}
        try:
            response = self.client.post(
                os.environ["SUPABASE_URL"].rstrip("/")
                + "/functions/v1/campus-semantic",
                headers={"x-campus-token": os.environ["CAMPUS_SEARCH_TOKEN"]},
                json={"question": question},
                timeout=5,
            )
            response.raise_for_status()
            return {
                (r["notice"], int(r["pos"])): float(r["score"])
                for r in response.json()["hits"]
                if 0.70 <= float(r["score"]) <= 1.001
            }
        except (httpx.HTTPError, KeyError, ValueError, TypeError, OverflowError):
            return {}

    def exam_rows(self, codes):
        """Fetch exact codes independently of the top-K vector candidates."""
        result = []
        for i in range(0, len(codes), 128):
            response = self.client.post(
                "rpc/campus_exam_lookup", json={"p_codes": codes[i : i + 128]}
            )
            response.raise_for_status()
            for row in response.json():
                result.append((row["notice"], row["digest"], row["pos"], row["exam"]))
        return result
