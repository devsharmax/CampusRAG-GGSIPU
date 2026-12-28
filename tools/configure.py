"""Create private Compose settings and fetch the verified local generator."""

import argparse
import hashlib
import os
import secrets
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "runtime" / "generator" / "qwen.gguf"
URL = (
    "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/"
    "9217f5db79a29953eb74d5343926648285ec7e67/qwen2.5-0.5b-instruct-q4_k_m.gguf"
)
DIGEST = "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db"
SIZE = 491400032


def verified(file):
    if not file.is_file() or file.stat().st_size != SIZE:
        return False
    with file.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() == DIGEST


def install():
    MODEL.parent.mkdir(parents=True, exist_ok=True)
    if verified(MODEL):
        return
    print("Downloading Qwen2.5 0.5B Instruct for local inference (469 MiB)", flush=True)
    with tempfile.TemporaryDirectory(dir=MODEL.parent) as temp:
        tmp = Path(temp) / "model"
        with (
            urllib.request.urlopen(URL, timeout=120) as response,
            tmp.open("wb") as out,
        ):
            while block := response.read(1024 * 1024):
                out.write(block)
                if out.tell() > SIZE:
                    raise ValueError("Unexpected model size")
        if not verified(tmp):
            raise ValueError("Model verification failed")
        tmp.chmod(0o644)
        tmp.replace(MODEL)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--skip-model",
        action="store_true",
        help="Create settings without downloading weights (CI only)",
    )
    args = parser.parse_args()
    path = ROOT / ".env"
    if not path.exists():
        with os.fdopen(
            os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w"
        ) as f:
            print("POSTGRES_PASSWORD=" + secrets.token_hex(24), file=f)
            print("RETRIEVAL_MODE=hybrid", file=f)
    if not args.skip_model:
        install()
    print("Local configuration ready")


if __name__ == "__main__":
    main()
