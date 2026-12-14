from contextlib import asynccontextmanager
from typing import Annotated
from fastapi import Depends, FastAPI, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from db import Base, Branch, Repo, Session, engine
from storage import Repository, fail, safe_name
from diff_engine import DiffEngine
from merge_engine import BranchManager, MergeService
from metrics import MERGES, metrics, observe
from twin import router as twin_router


@asynccontextmanager
async def lifespan(app):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title='mini-vcs', version='0.5.0', lifespan=lifespan)

app.include_router(twin_router)
app.middleware('http')(observe)
app.add_api_route('/metrics', metrics, methods=['GET'], include_in_schema=False)


def session():
    with Session() as db:
        try:
            yield db
        except Exception:
            db.rollback()
            raise


DB = Annotated[object, Depends(session)]
RID = Annotated[int, Query(gt=0)]


class Name(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class Add(BaseModel):
    files: dict[str, str] = Field(min_length=1, max_length=1000)


class CommitIn(BaseModel):
    message: str = Field(min_length=1, max_length=500, pattern=r'\S')
    author: str = Field(default='developer', min_length=1, max_length=100)


class BranchIn(Name):
    ref: str = 'HEAD'


class Checkout(BaseModel):
    ref: str = Field(min_length=1, max_length=100)


def save(db):
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        fail(409, 'Duplicate or inconsistent metadata')


@app.get('/health')
def health(db: DB):
    try:
        db.execute(text('SELECT 1'))
    except SQLAlchemyError:
        fail(503, 'Database unavailable')
    return {'status': 'ok'}


@app.post('/repos', status_code=201)
def create_repo(body: Name, db: DB):
    name = safe_name(body.name)
    r = Repo(name=name, current='main', staged={}, working={})
    db.add(r)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        fail(409, 'Repository already exists')
    db.add(Branch(repo_id=r.id, name='main'))
    save(db)
    return {'id': r.id, 'name': r.name}


@app.get('/repos')
def list_repos(db: DB):
    return [{'id': r.id, 'name': r.name} for r in db.scalars(select(Repo))]


@app.get('/repos/{repo_id}')
def get_repo(repo_id: int, db: DB):
    r = Repository(db, repo_id)
    return {'id': repo_id, 'name': r.repo.name, **r.status()}


@app.post('/add')
def add(body: Add, repo_id: RID, db: DB):
    result = Repository(db, repo_id).add(body.files)
    save(db)
    return result


@app.post('/commits', status_code=201)
def commit(body: CommitIn, repo_id: RID, db: DB):
    sha = Repository(db, repo_id).commit(body.message, body.author)
    save(db)
    return {'sha': sha}


@app.get('/commits')
def history(repo_id: RID, db: DB):
    return Repository(db, repo_id).history()


@app.get('/status')
def status(repo_id: RID, db: DB):
    return Repository(db, repo_id).status()


@app.get('/diff')
def diff(repo_id: RID, db: DB, a: str = 'HEAD', b: str = 'WORK'):
    return {'diff': DiffEngine(Repository(db, repo_id)).diff(a, b)}


@app.get('/tree')
def tree(repo_id: RID, db: DB):
    r = Repository(db, repo_id)
    return {'commits': r.all_commits(), 'branches': BranchManager(r).list()}


@app.post('/branches', status_code=201)
def create_branch(body: BranchIn, repo_id: RID, db: DB):
    result = BranchManager(Repository(db, repo_id)).create(body.name, body.ref)
    save(db)
    return result


@app.get('/branches')
def branches(repo_id: RID, db: DB):
    return BranchManager(Repository(db, repo_id)).list()


@app.delete('/branches/{name}')
def delete_branch(name: str, repo_id: RID, db: DB):
    BranchManager(Repository(db, repo_id)).delete(name)
    save(db)
    return {'deleted': name}


@app.post('/checkout')
def checkout(body: Checkout, repo_id: RID, db: DB):
    result = BranchManager(Repository(db, repo_id)).checkout(body.ref)
    save(db)
    return result


@app.post('/merge')
def merge(body: Name, repo_id: RID, db: DB):
    result = MergeService(Repository(db, repo_id)).merge(body.name)
    save(db)
    MERGES.labels(result['kind']).inc()
    return result


@app.post('/merge/abort')
def abort(repo_id: RID, db: DB):
    result = MergeService(Repository(db, repo_id)).abort()
    save(db)
    return result
