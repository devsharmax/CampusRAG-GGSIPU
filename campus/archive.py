"""Optional server-only, content-addressed PDF archive in private Supabase Storage."""

import os
import re
from hashlib import sha256

import httpx


def archive_pdf(data):
    origin = os.getenv("SUPABASE_URL", "").rstrip("/")
    key = os.getenv("SUPABASE_STORAGE_KEY", "")
    if not origin and not key:
        return
    if not re.fullmatch(r"https://[a-z0-9-]+[.]supabase[.]co", origin) or not key:
        raise ValueError("Configure both Supabase storage settings")
    name = sha256(data).hexdigest() + ".pdf"
    headers = {"apikey": key, "Content-Type": "application/pdf", "x-upsert": "true"}
    if not key.startswith("sb_secret_"):
        headers["Authorization"] = "Bearer " + key
    response = httpx.post(
        f"{origin}/storage/v1/object/campus-notices/{name}",
        content=data,
        headers=headers,
        timeout=40,
        follow_redirects=False,
    )
    response.raise_for_status()
