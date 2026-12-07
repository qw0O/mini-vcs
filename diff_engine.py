class MyersDiff:
    """Shortest edit script, Myers O(ND) frontier and backtracking."""
    def compute(self, a, b):
        n, m = len(a), len(b)
        v = {1: 0}
        trace = []
        for d in range(n + m + 1):
            trace.append(v.copy())
            for k in range(-d, d + 1, 2):
                if k == -d or (k != d and v.get(k-1, -1) < v.get(k+1, -1)):
                    x = v[k+1]
                else:
                    x = v[k-1] + 1
                y = x-k
                while x < n and y < m and a[x] == b[y]:
                    x += 1
                    y += 1
                v[k] = x
                if x >= n and y >= m:
                    return self.backtrack(trace, a, b)
        return []

    @staticmethod
    def backtrack(trace, a, b):
        x, y = len(a), len(b)
        edits = []
        for d in range(len(trace)-1, -1, -1):
            v = trace[d]
            k = x-y
            prev = k+1 if k == -d or (k != d and v.get(k-1, -1) < v.get(k+1, -1)) else k-1
            px = v[prev]
            py = px-prev
            while x > px and y > py:
                edits.append((' ', a[x-1]))
                x -= 1
                y -= 1
            if d:
                if x == px:
                    edits.append(('+', b[y-1]))
                    y -= 1
                else:
                    edits.append(('-', a[x-1]))
                    x -= 1
        return list(reversed(edits))


class DiffEngine:
    def __init__(self, repository, algorithm=None):
        self.repo = repository
        self.algorithm = algorithm or MyersDiff()

    def lines(self, tree, path):
        return self.repo.objects.get(tree[path]).decode().splitlines(keepends=True) if path in tree else []

    def diff(self, a, b):
        left = self.repo.repo.working if a == 'WORK' else self.repo.tree(self.repo.resolve(a))
        right = self.repo.repo.working if b == 'WORK' else self.repo.tree(self.repo.resolve(b))
        result = []
        for path in sorted(left.keys() | right.keys()):
            if left.get(path) == right.get(path):
                continue
            la, lb = self.lines(left, path), self.lines(right, path)
            edits = self.algorithm.compute(la, lb)
            # One full-context unified hunk per file; valid for patch display.
            result.extend([f'--- {"a/"+path if path in left else "/dev/null"}\n',
                           f'+++ {"b/"+path if path in right else "/dev/null"}\n',
                           f'@@ -{1 if la else 0},{len(la)} +{1 if lb else 0},{len(lb)} @@\n'])
            for tag, line in edits:
                result.append(tag + line if line.endswith('\n') else tag + line + '\n\\ No newline at end of file\n')
        return ''.join(result)
