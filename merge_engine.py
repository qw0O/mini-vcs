from collections import deque
from sqlalchemy import select
from db import Branch
from diff_engine import MyersDiff
from storage import fail, safe_name


class BranchManager:
    def __init__(self, repo):
        self.r = repo

    def list(self):
        return [{'name': b.name, 'head': b.head} for b in self.r.db.scalars(
            select(Branch).where(Branch.repo_id == self.r.repo.id).order_by(Branch.name))]

    def create(self, name, ref):
        safe_name(name)
        if name in ('HEAD', 'WORK'):
            fail(422, 'Reserved branch name')
        if self.r.db.get(Branch, (self.r.repo.id, name)):
            fail(409, 'Branch already exists')
        head = self.r.resolve(ref)
        if not head:
            fail(409, 'Create an initial commit first')
        self.r.db.add(Branch(repo_id=self.r.repo.id, name=name, head=head))
        return {'name': name, 'head': head}

    def delete(self, name):
        if self.r.repo.current == name or self.r.repo.merging:
            fail(409, 'Cannot delete current branch or during merge')
        self.r.db.delete(self.r.branch(name))

    def checkout(self, ref):
        if not self.r.status()['clean']:
            fail(409, 'Commit or abort changes first')
        b = self.r.db.get(Branch, (self.r.repo.id, ref))
        head = self.r.resolve(ref)
        if b:
            self.r.repo.current = ref
            self.r.repo.detached = None
        elif ref != 'HEAD':
            self.r.repo.detached = head
        self.r.repo.working = self.r.tree(head)
        return self.r.status()


def changes(base, modified):
    result = []
    pos, start, replacement = 0, None, []
    for tag, line in MyersDiff().compute(base, modified):
        if tag == ' ':
            if start is not None:
                result.append((start, pos, replacement))
                start, replacement = None, []
            pos += 1
        else:
            if start is None:
                start = pos
            if tag == '-':
                pos += 1
            else:
                replacement.append(line)
    if start is not None:
        result.append((start, pos, replacement))
    return result


class ThreeWayMerger:
    @staticmethod
    def merge3(base, ours, theirs):
        if ours == theirs:
            return ours, False
        if ours == base:
            return theirs, False
        if theirs == base:
            return ours, False
        if ours is not None and theirs is not None and base is not None:
            base_lines = base.splitlines(keepends=True)
            left, right = changes(base_lines, ours.splitlines(keepends=True)), changes(base_lines, theirs.splitlines(keepends=True))
            combined = list(left)
            for r in right:
                if r in left:
                    continue
                if any(max(l[0], r[0]) < min(l[1], r[1]) or l[0] == r[0]
                       or l[0] < r[0] < l[1] or r[0] < l[0] < r[1] for l in left):
                    break
                combined.append(r)
            else:
                for start, end, repl in sorted(combined, key=lambda c: c[0], reverse=True):
                    base_lines[start:end] = repl
                return ''.join(base_lines), False
        return f'<<<<<<< HEAD\n{(ours or "").rstrip()}\n=======\n{(theirs or "").rstrip()}\n>>>>>>> theirs\n', True


class MergeService:
    def __init__(self, repo):
        self.r = repo

    def ancestors(self, sha):
        distances = {}
        todo = deque([(sha, 0)])
        while todo:
            s, d = todo.popleft()
            if s and s not in distances:
                distances[s] = d
                todo.extend((p, d+1) for p in self.r.get_commit(s).parents)
        return distances

    def find_lca(self, a, b):
        aa, bb = self.ancestors(a), self.ancestors(b)
        common = aa.keys() & bb.keys()
        return min(common, key=lambda s: (aa[s]+bb[s], max(aa[s], bb[s]), s)) if common else None

    def merge(self, branch):
        if not self.r.status()['clean'] or self.r.repo.detached:
            fail(409, 'Merge requires clean attached HEAD')
        ours, theirs = self.r.head(), self.r.branch(branch).head
        if not theirs:
            fail(409, 'Source branch is empty')
        if theirs == ours or theirs in self.ancestors(ours):
            return {'kind': 'up-to-date', 'head': ours}
        if ours is None or ours in self.ancestors(theirs):
            self.r.set_head(theirs)
            self.r.repo.working = self.r.tree(theirs)
            return {'kind': 'fast-forward', 'head': theirs}
        base = self.find_lca(ours, theirs)
        bt, ot, tt = (self.r.tree(s) for s in (base, ours, theirs))
        tree, conflicts = {}, []
        for path in sorted(bt.keys() | ot.keys() | tt.keys()):
            texts = [self.r.objects.get(t[path]).decode() if path in t else None for t in (bt, ot, tt)]
            merged, conflict = ThreeWayMerger.merge3(*texts)
            if merged is not None:
                tree[path] = self.r.objects.put(merged.encode())
            if conflict:
                conflicts.append({'path': path, 'markers': merged})
        if conflicts:
            self.r.repo.merging = {'orig_head': ours, 'theirs': theirs, 'conflicts': conflicts}
            self.r.repo.working = tree
            return {'kind': 'conflict', 'head': ours, 'conflicts': conflicts}
        sha = self.r.create_commit(tree, [ours, theirs], f'Merge {branch}', 'mini-vcs')
        return {'kind': 'three-way', 'head': sha}

    def abort(self):
        if not self.r.repo.merging:
            fail(409, 'No merge in progress')
        sha = self.r.repo.merging['orig_head']
        self.r.set_head(sha)
        self.r.repo.working = self.r.tree(sha)
        self.r.repo.staged = {}
        self.r.repo.merging = None
        return self.r.status()
