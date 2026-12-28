"""Create Compose settings without overwriting existing secrets."""

import os
import secrets
from pathlib import Path

path = Path(__file__).resolve().parents[1] / ".env"
if not path.exists():
    with os.fdopen(
        os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w"
    ) as f:
        print("POSTGRES_PASSWORD=" + secrets.token_hex(24), file=f)
        print("RETRIEVAL_MODE=hybrid", file=f)
print("Local configuration ready")
