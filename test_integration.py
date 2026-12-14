"""Real PostgreSQL 16, provisioned and removed by Testcontainers."""
import pytest
from sqlalchemy import create_engine, select, inspect, text
from sqlalchemy.orm import sessionmaker
from fastapi.testclient import TestClient
from db import Repo, Commit, Branch
import Rest
import storage
from test_main import repo, post, commit


@pytest.fixture(scope='module')
def postgres_url():
    from testcontainers.postgres import PostgresContainer
    with PostgresContainer('postgres:16-alpine', driver='psycopg') as container:
        yield container.get_connection_url()


@pytest.fixture
def pg(postgres_url, tmp_path, monkeypatch):
    engine = create_engine(postgres_url)
    monkeypatch.setattr(Rest, 'engine', engine)
    monkeypatch.setattr(Rest, 'Session', sessionmaker(bind=engine, expire_on_commit=False))
    monkeypatch.setattr(storage, 'DATA', tmp_path)
    try:
        Rest.Base.metadata.drop_all(engine)
        with TestClient(Rest.app) as c:
            yield c, engine
    finally:
        engine.dispose()


def test_pg_t1_schema_persistence_rollback(pg):
    c, engine = pg
    assert {'repositories','branches','commits'} <= set(inspect(engine).get_table_names())
    rid = repo(c)
    sha = commit(c,rid,'persistent\n')
    assert c.post('/repos',json={'name':'test'}).status_code == 409
    with engine.connect() as db:
        assert db.execute(text('SELECT count(*) FROM repositories')).scalar_one() == 1
        assert db.execute(select(Branch.head).where(Branch.repo_id==rid)).scalar_one()==sha
    # A new HTTP client / lifespan, same persistent DB and object directory.
    with TestClient(Rest.app) as reopened:
        assert reopened.get('/commits',params={'repo_id':rid}).json()[0]['sha']==sha
        assert reopened.get('/health').status_code==200


def test_pg_t2_snapshot_read_only(pg):
    c, engine=pg
    rid=repo(c)
    a=commit(c,rid,'a\nb\n')
    b=commit(c,rid,'A\nb\n')
    q={'repo_id':rid}
    with engine.connect() as db:
        before=db.execute(select(Commit.sha,Commit.tree).where(Commit.repo_id==rid).order_by(Commit.sha)).all()
    assert '-a\n+A\n' in c.get('/diff',params={**q,'a':a,'b':b}).json()['diff']
    with engine.connect() as db:
        assert db.execute(select(Commit.sha,Commit.tree).where(Commit.repo_id==rid).order_by(Commit.sha)).all()==before


def test_pg_t3_conflict_abort_persists(pg):
    c, engine=pg
    rid=repo(c)
    commit(c,rid,'base\n')
    post(c,rid,'/branches',{'name':'other'},201)
    a=commit(c,rid,'ours\n')
    post(c,rid,'/checkout',{'ref':'other'})
    commit(c,rid,'theirs\n')
    post(c,rid,'/checkout',{'ref':'main'})
    assert post(c,rid,'/merge',{'name':'other'})['kind']=='conflict'
    with engine.connect() as db:
        assert db.execute(select(Repo.merging).where(Repo.id==rid)).scalar_one()['orig_head']==a
    post(c,rid,'/commits',{'message':'blocked'},409)
    assert post(c,rid,'/merge/abort')['head']==a
    with engine.connect() as db:
        assert db.execute(select(Repo.merging).where(Repo.id==rid)).scalar_one() is None
        assert db.execute(select(Branch.head).where(Branch.repo_id==rid,Branch.name=='main')).scalar_one()==a
