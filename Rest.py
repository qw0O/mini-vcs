from contextlib import asynccontextmanager
from fastapi import FastAPI
from db import Base, engine

@asynccontextmanager
async def lifespan(app):
    Base.metadata.create_all(engine)
    yield

app = FastAPI(title='mini-vcs', version='0.3.0', lifespan=lifespan)

@app.get('/health')
def health():
    return {'status': 'ok'}
