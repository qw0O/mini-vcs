import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import PurePosixPath
from fastapi import HTTPException
from sqlalchemy import select
from db import DATA, Branch, Commit, Repo


def fail(status, detail):
    raise HTTPException(status, detail)


def safe_path(path):
    p = PurePosixPath(path)
    if (not path or p.is_absolute() or '\\' in path or ':' in path or '\x00' in path
            or any(x in ('', '.', '..', '.vcs', '.git') for x in path.split('/'))):
        fail(422, 'Invalid repository path')
    return path


def safe_name(name):
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,100}(?:\.[A-Za-z0-9_-]+)*', name) or len(name) > 100:
        fail(422, 'Invalid repository or branch name')
    return name


class ObjectStore:
    def __init__(self, repo_id):
        self.root = DATA / str(repo_id) / '.vcs' / 'objects'
        self.root.mkdir(parents=True, exist_ok=True)

    def put(self, data):
        sha = hashlib.sha1(data).hexdigest()
        path = self.root / sha
        if not path.exists():
            path.write_bytes(data)
        return sha

    def get(self, sha):
        if not re.fullmatch(r'[0-9a-f]{40}', sha):
            fail(422, 'Invalid SHA-1')
        path = self.root / sha
        if not path.is_file():
            fail(404, 'Object not found')
        data = path.read_bytes()
        if hashlib.sha1(data).hexdigest() != sha:
            fail(500, 'Object integrity check failed')
        return data


class Repository:
    def __init__(self, session, repo_id):
        self.db = session
        self.repo = session.get(Repo, repo_id)
        if self.repo is None:
            fail(404, 'Repository not found')
        self.objects = ObjectStore(repo_id)

    def branch(self, name=None):
        branch = self.db.get(Branch, (self.repo.id, name or self.repo.current))
        if branch is None:
            fail(404, 'Branch not found')
        return branch

    def head(self):
        return self.repo.detached or self.branch().head

    def get_commit(self, sha):
        c = self.db.get(Commit, (self.repo.id, sha))
        if c is None:
            fail(404, 'Commit not found')
        return c

    def resolve(self, ref):
        if ref == 'HEAD':
            return self.head()
        b = self.db.get(Branch, (self.repo.id, ref))
        return b.head if b else self.get_commit(ref).sha

    def tree(self, sha):
        return dict(self.get_commit(sha).tree) if sha else {}

    def set_head(self, sha):
        if self.repo.detached:
            self.repo.detached = sha
        else:
            self.branch().head = sha

    def add(self, files):
        if self.repo.merging:
            fail(409, 'Abort conflicting merge first')
        staged, working = dict(self.repo.staged), dict(self.repo.working)
        for path, text in files.items():
            safe_path(path)
            if '\x00' in text:
                fail(422, 'Only UTF-8 text is supported')
            sha = self.objects.put(text.encode('utf-8'))
            staged[path] = working[path] = sha
        self.repo.staged, self.repo.working = staged, working
        return {'staged': staged}

    def create_commit(self, tree, parents, message, author):
        record = dict(tree=tree, parents=parents, message=message, author=author,
                      timestamp=datetime.now(timezone.utc).isoformat())
        sha = self.objects.put(json.dumps(record, ensure_ascii=False, sort_keys=True).encode())
        self.db.add(Commit(repo_id=self.repo.id, sha=sha, **record))
        self.set_head(sha)
        self.repo.staged = {}
        self.repo.working = tree
        self.db.flush()
        return sha

    def commit(self, message, author):
        if self.repo.merging:
            fail(409, 'Unresolved merge conflicts')
        head = self.head()
        previous = self.tree(head)
        tree = {**previous, **self.repo.staged}
        if tree == previous:
            fail(409, 'No changes to commit')
        return self.create_commit(tree, [head] if head else [], message, author)

    def history(self):
        pending = [self.head()] if self.head() else []
        seen, result = set(), []
        while pending:
            sha = pending.pop(0)
            if sha in seen:
                continue
            seen.add(sha)
            c = self.get_commit(sha)
            result.append(commit_json(c))
            pending.extend(c.parents)
        return result

    def all_commits(self):
        return [commit_json(c) for c in self.db.scalars(select(Commit).where(Commit.repo_id == self.repo.id))]

    def status(self):
        return dict(head=self.head(), branch=None if self.repo.detached else self.repo.current,
                    staged=self.repo.staged, working=self.repo.working,
                    merge=self.repo.merging, clean=not self.repo.staged and not self.repo.merging)


def commit_json(c):
    return {k: getattr(c, k) for k in ('sha', 'tree', 'parents', 'message', 'author', 'timestamp')}
