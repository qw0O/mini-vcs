import os
from pathlib import Path
from sqlalchemy import create_engine, Integer, String, JSON, ForeignKey
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

DATA = Path(os.getenv('VCS_DATA', 'data')).resolve()
DATA.mkdir(parents=True, exist_ok=True)
URL = os.getenv('DATABASE_URL', f'sqlite:///{DATA / "metadata.db"}')
engine = create_engine(URL, connect_args={'check_same_thread': False} if URL.startswith('sqlite') else {})
Session = sessionmaker(bind=engine, expire_on_commit=False)

class Base(DeclarativeBase):
    pass

class Repo(Base):
    __tablename__ = 'repositories'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    current: Mapped[str] = mapped_column(String(100), default='main')
    detached: Mapped[str | None] = mapped_column(String(40), nullable=True)
    staged: Mapped[dict] = mapped_column(JSON, default=dict)
    working: Mapped[dict] = mapped_column(JSON, default=dict)
    merging: Mapped[dict | None] = mapped_column(JSON, nullable=True)

class Branch(Base):
    __tablename__ = 'branches'
    repo_id: Mapped[int] = mapped_column(ForeignKey('repositories.id'), primary_key=True)
    name: Mapped[str] = mapped_column(String(100), primary_key=True)
    head: Mapped[str | None] = mapped_column(String(40), nullable=True)

class Commit(Base):
    __tablename__ = 'commits'
    repo_id: Mapped[int] = mapped_column(ForeignKey('repositories.id'), primary_key=True)
    sha: Mapped[str] = mapped_column(String(40), primary_key=True)
    tree: Mapped[dict] = mapped_column(JSON)
    parents: Mapped[list] = mapped_column(JSON)
    message: Mapped[str] = mapped_column(String(500))
    author: Mapped[str] = mapped_column(String(100))
    timestamp: Mapped[str] = mapped_column(String(40))
