import os

os.environ.update(
    APP_ENV="production",
    CAMPUS_READER="1",
    RETRIEVAL_MODE="lexical",
    CAMPUS_HOME="/tmp/campusrag",
    REQUESTS_PER_MINUTE="10",
    LLM_BASE_URL="https://api.groq.com/openai/v1" if os.getenv("GROQ_API_KEY") else "off",
    LLM_API_KEY=os.getenv("GROQ_API_KEY", ""),
    LLM_MODEL=os.getenv("GROQ_MODEL", "llama-3.1-8b-instant"),
)
from server import app  # noqa: E402,F401
