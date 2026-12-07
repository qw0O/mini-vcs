import os
from uuid import uuid4
import tempfile

os.environ['VCS_DATA'] = tempfile.mkdtemp(prefix='mini-vcs-test-')
os.environ.setdefault('DATABASE_URL', 'sqlite:///' + os.environ['VCS_DATA'] + '/test.db')
from fastapi.testclient import TestClient  # noqa: E402
from Rest import app  # noqa: E402
from diff_engine import MyersDiff  # noqa: E402
from merge_engine import ThreeWayMerger  # noqa: E402


def test_myers():
    a, b = list('ABCABBA'), list('CBABAC')
    edits = MyersDiff().compute(a, b)
    assert [x for op, x in edits if op != '+'] == a
    assert [x for op, x in edits if op != '-'] == b
    assert sum(op != ' ' for op, _ in edits) == 5


def test_merge_lines():
    assert ThreeWayMerger.merge3('a\nb\nc\n', 'A\nb\nc\n', 'a\nb\nC\n') == ('A\nb\nC\n', False)


def test_api():
    with TestClient(app) as c:
        assert c.get('/health').status_code == 200
        rid = c.post('/repos', json={'name': uuid4().hex}).json()['id']
        q = {'repo_id': rid}
        def post(path, body=None, expected=200):
            r = c.post(path, params=q, json=body)
            assert r.status_code == expected, r.text
            return r.json()
        def add(content):
            post('/add', {'files': {'demo.txt': content}})
        def commit(message):
            return post('/commits', {'message': message}, 201)['sha']
        post('/add', {'files': {'../bad': 'x'}}, 422)
        post('/commits', {'message': 'empty'}, 409)
        add('a\nb\nc\n')
        first = commit('initial')
        post('/branches', {'name': 'feature'}, 201)
        post('/checkout', {'ref': 'feature'})
        add('A\nb\nc\n')
        second = commit('feature')
        assert '+A' in c.get('/diff', params={**q, 'a': first, 'b': second}).json()['diff']
        post('/checkout', {'ref': 'main'})
        assert post('/merge', {'name': 'feature'})['kind'] == 'fast-forward'
        post('/branches', {'name': 'other'}, 201)
        add('main\nb\nc\n')
        ours = commit('main')
        post('/checkout', {'ref': 'other'})
        add('other\nb\nc\n')
        commit('other')
        post('/checkout', {'ref': 'main'})
        assert post('/merge', {'name': 'other'})['kind'] == 'conflict'
        post('/commits', {'message': 'blocked'}, 409)
        assert post('/merge/abort')['head'] == ours
        assert c.get('/status', params=q).json()['clean']
        assert c.delete('/branches/other', params=q).status_code == 200
        assert c.get('/commits', params=q).status_code == 200
        assert c.get('/tree', params=q).status_code == 200
        assert c.get('/repos/999999999').status_code == 404


def test_three_way_and_dedup():
    from pathlib import Path
    with TestClient(app) as c:
        rid = c.post('/repos', json={'name': uuid4().hex}).json()['id']
        q = {'repo_id': rid}
        def post(path, body, status=200):
            result = c.post(path, params=q, json=body)
            assert result.status_code == status, result.text
            return result.json()
        post('/add', {'files': {'a.txt': 'a\nb\nc\n', 'copy.txt': 'a\nb\nc\n'}})
        objects = Path(os.environ['VCS_DATA']) / str(rid) / '.vcs' / 'objects'
        assert len(list(objects.iterdir())) == 1
        post('/commits', {'message': 'base'}, 201)
        post('/branches', {'name': 'feature'}, 201)
        post('/add', {'files': {'a.txt': 'A\nb\nc\n'}})
        post('/commits', {'message': 'main'}, 201)
        post('/checkout', {'ref': 'feature'})
        post('/add', {'files': {'a.txt': 'a\nb\nC\n'}})
        post('/commits', {'message': 'feature'}, 201)
        post('/checkout', {'ref': 'main'})
        merged = post('/merge', {'name': 'feature'})
        assert merged['kind'] == 'three-way'
        head = c.get('/commits', params=q).json()[0]
        assert len(head['parents']) == 2
        assert (objects / head['tree']['a.txt']).read_text() == 'A\nb\nC\n'
