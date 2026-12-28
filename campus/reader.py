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
