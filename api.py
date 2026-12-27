"""Optional local service for the reviewed GGSIPU snapshot."""
from typing import Literal

from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, ConfigDict
from retrieval import NOTICES, ROOT, retrieve

app = FastAPI(title='CampusRAG | GGSIPU snapshot', version='0.1')


class Question(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra='forbid')
    question: str = Field(min_length=1, max_length=500)
    category: Literal['All', 'Exams', 'Campus', 'Admissions', 'Events'] = 'All'


@app.get('/')
def home():
    return FileResponse(ROOT / 'CampusRAG.html')


@app.get('/v1/notices')
def notices():
    return NOTICES


@app.post('/v1/ask')
def ask(body: Question):
    results = retrieve(body.question, body.category)
    return {'status': 'related' if results else 'unavailable', 'sources': results}
