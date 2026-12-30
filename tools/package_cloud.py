"""Create a secret-free Vercel project with only the read-only API and client."""

from pathlib import Path
from shutil import copyfile

root = Path(__file__).resolve().parents[1]
out = root / "runtime" / "vercel"
files = {
    "data/aliases.yaml": "data/aliases.yaml",
    "infra/cloud/vercel.json": "vercel.json",
    "infra/cloud/entry.py": "api/index.py",
    "api.py": "server.py",
    "UniQuery-RAG.html": "public/index.html",
    "retrieval.py": "retrieval.py",
}
for name in (
    "__init__",
    "store",
    "automatic",
    "batches",
    "generate",
    "models",
    "engine",
    "dialogue",
    "reader",
    "sheets",
    "papers",
    "vectors",
):
    files[f"campus/{name}.py"] = f"campus/{name}.py"
for name in ("search", "scope", "notices"):
    files[f"data/{name}.json"] = f"data/{name}.json"
for src, dest in files.items():
    (out / dest).parent.mkdir(parents=True, exist_ok=True)
    copyfile(root / src, out / dest)
packages = ("fastapi", "httpx", "numpy", "sqlalchemy", "pydantic", "tzdata", "pyyaml")
(out / "requirements.txt").write_text(
    "".join(
        line
        for line in (root / "requirements.txt").read_text().splitlines(True)
        if line.partition("==")[0] in packages
    )
)
(out / ".python-version").write_text("3.12\n")
