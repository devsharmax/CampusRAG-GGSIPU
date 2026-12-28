"""Checksum-verified downloads. No model-supplied Python is executed."""

import os
import tempfile
from hashlib import sha256
from pathlib import Path

import httpx

from retrieval import ROOT

HOME = Path(os.getenv("CAMPUS_HOME", ROOT / "runtime"))
MODELS = HOME / "models"
ENC = "all-MiniLM-L6-v2"
RANK = "ms-marco-MiniLM-L-6-v2"
FILES = {
    ENC: (
        "afdb6f1a0e45b715d0bb9b11772f032c399babd23bfc31fed1c170afc848bdb1",
        "da0e79933b9ed51798a3ae27893d3c5fa4a201126cef75586296df9b4d2c62a0",
    ),
    RANK: (
        "e9d8ebf845c413e981c175bfe49a3bfa9b3dcce2a3ba54875ee5df5a58639fbe",
        "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66",
    ),
}


def paths(model):
    return [
        MODELS / (model + "-" + name)
        for name in ("model_quantized.onnx", "tokenizer.json")
    ]


def verify(path, digest):
    return path.is_file() and sha256(path.read_bytes()).hexdigest() == digest


def install():
    MODELS.mkdir(parents=True, exist_ok=True)
    for model, checks in FILES.items():
        for path, name, digest in zip(
            paths(model), ("onnx/model_quantized.onnx", "tokenizer.json"), checks
        ):
            if verify(path, digest):
                continue
            url = f"https://huggingface.co/Xenova/{model}/resolve/main/{name}"
            with tempfile.TemporaryDirectory(dir=MODELS) as directory:
                tmp = Path(directory) / "download"
                with (
                    httpx.stream("GET", url, follow_redirects=True, timeout=90) as r,
                    tmp.open("wb") as f,
                ):
                    r.raise_for_status()
                    for part in r.iter_bytes():
                        f.write(part)
                        if f.tell() > 50_000_000:
                            raise ValueError("Model size limit")
                if not verify(tmp, digest):
                    raise ValueError(f"Unexpected model digest for {name}")
                tmp.replace(path)
    print("Encoder and cross-encoder verified")


if __name__ == "__main__":
    install()
