"""Ten test cases: API components with SQLite, plus pure algorithms."""
import hashlib
from unittest.mock import patch
from sqlalchemy.exc import OperationalError
from prometheus_client.parser import text_string_to_metric_families
from diff_engine import MyersDiff
from merge_engine import ThreeWayMerger
from storage import ObjectStore
import Rest


def repo(c, name='test'):
    r = c.post('/repos', json={'name': name})
    assert r.status_code == 201, r.text
    return r.json()['id']


def post(c, rid, path, body=None, expected=200):
    r = c.post(path, params={'repo_id': rid}, json=body)
    assert r.status_code == expected, r.text
    return r.json()


def commit(c, rid, content, message='snapshot'):
    post(c, rid, '/add', {'files': {'a.txt': content}})
    return post(c, rid, '/commits', {'message': message}, 201)['sha']


def test_t1_repository_and_validation(client):
    rid = repo(client)
    assert client.get('/repos').json() == [{'id': rid, 'name': 'test'}]
    assert client.get(f'/repos/{rid}').json()['branch'] == 'main'
    assert client.post('/repos', json={'name': 'test'}).status_code == 409
    for name in ('', 'a'*101, '../bad'):
        assert client.post('/repos', json={'name': name}).status_code == 422
    assert client.get('/repos/999999').status_code == 404


def test_t1_commit_history_dedup(client):
    rid = repo(client)
    assert client.get('/health').json() == {'status': 'ok'}
    data = 'строка\n'
    r = post(client, rid, '/add', {'files': {'a.txt': data, 'copy.txt': data}})
    sha = hashlib.sha1(data.encode()).hexdigest()
    assert r['staged'] == {'a.txt': sha, 'copy.txt': sha}
    objects = ObjectStore(rid)
    assert len(list(objects.root.iterdir())) == 1
    assert objects.get(sha) == data.encode()
    first = post(client, rid, '/commits', {'message': 'base'}, 201)['sha']
    second = commit(client, rid, 'new\n', 'second')
    hist = client.get('/commits', params={'repo_id': rid}).json()
    assert [h['sha'] for h in hist] == [second, first]
    assert hist[0]['parents'] == [first]
    assert client.get('/status', params={'repo_id': rid}).json()['clean']
    assert len(client.get('/tree', params={'repo_id': rid}).json()['commits']) == 2


def test_t1_invalid_and_boundary(client):
    rid = repo(client)
    post(client, rid, '/commits', {'message': 'empty'}, 409)
    for path in ('../bad', '/absolute', '.vcs/data', 'a\\b'):
        post(client, rid, '/add', {'files': {path: 'x'}}, 422)
    post(client, rid, '/add', {'files': {'a': '\x00'}}, 422)
    post(client, rid, '/add', {'files': {}}, 422)
    post(client, rid, '/add', {'files': {str(i): '' for i in range(1001)}}, 422)
    post(client, rid, '/add', {'files': {str(i): '' for i in range(1000)}})
    post(client, rid, '/commits', {'message': 'x'*501}, 422)
    post(client, rid, '/commits', {'message': 'x'*500}, 201)
    post(client, rid, '/commits', {'message': 'no changes'}, 409)


def test_t2_myers_edges():
    for a,b,d in [('ABCABBA','CBABAC',5), ('','abc',3), ('abc','',3), ('abc','abc',0), ('','',0)]:
        edits = MyersDiff().compute(list(a), list(b))
        assert ''.join(x for op,x in edits if op != '+') == a
        assert ''.join(x for op,x in edits if op != '-') == b
        assert sum(op != ' ' for op,_ in edits) == d


def test_t2_diff_read_only(client):
    rid = repo(client)
    a = commit(client, rid, 'a\nb\n')
    b = commit(client, rid, 'A\nb\n')
    q = {'repo_id': rid}
    before = client.get('/status', params=q).json()
    diff = client.get('/diff', params={**q,'a':a,'b':b}).json()['diff']
    assert '--- a/a.txt\n+++ b/a.txt\n' in diff and '-a\n+A\n' in diff
    assert client.get('/diff', params={**q,'a':a,'b':a}).json() == {'diff':''}
    assert client.get('/diff', params={**q,'a':'missing','b':b}).status_code == 404
    assert client.get('/status', params=q).json() == before


def test_t3_branches_fast_forward(client):
    rid = repo(client)
    post(client,rid,'/branches',{'name':'feature'},409)
    a = commit(client,rid,'a\n')
    post(client,rid,'/branches',{'name':'HEAD'},422)
    post(client,rid,'/branches',{'name':'feature'},201)
    post(client,rid,'/branches',{'name':'feature'},409)
    post(client,rid,'/checkout',{'ref':'feature'})
    b = commit(client,rid,'b\n')
    assert a != b
    post(client,rid,'/checkout',{'ref':'main'})
    assert post(client,rid,'/merge',{'name':'feature'}) == {'kind':'fast-forward','head':b}
    assert post(client,rid,'/merge',{'name':'feature'})['kind'] == 'up-to-date'
    q={'repo_id':rid}
    assert len(client.get('/branches',params=q).json()) == 2
    assert client.delete('/branches/main',params=q).status_code == 409
    assert client.delete('/branches/feature',params=q).status_code == 200


def test_t3_three_way(client):
    assert ThreeWayMerger.merge3('a\nb\nc\n','A\nb\nc\n','a\nb\nC\n') == ('A\nb\nC\n',False)
    rid=repo(client)
    commit(client,rid,'a\nb\nc\n')
    post(client,rid,'/branches',{'name':'feature'},201)
    a=commit(client,rid,'A\nb\nc\n')
    post(client,rid,'/checkout',{'ref':'feature'})
    b=commit(client,rid,'a\nb\nC\n')
    post(client,rid,'/checkout',{'ref':'main'})
    r=post(client,rid,'/merge',{'name':'feature'})
    assert r['kind']=='three-way'
    h=client.get('/commits',params={'repo_id':rid}).json()[0]
    assert h['parents']==[a,b] and h['sha']==r['head']
    assert ObjectStore(rid).get(h['tree']['a.txt'])==b'A\nb\nC\n'


def test_t3_conflict_abort(client):
    rid=repo(client)
    commit(client,rid,'base\n')
    post(client,rid,'/branches',{'name':'other'},201)
    ours=commit(client,rid,'ours\n')
    post(client,rid,'/checkout',{'ref':'other'})
    commit(client,rid,'theirs\n')
    post(client,rid,'/checkout',{'ref':'main'})
    q={'repo_id':rid}
    before=client.get('/status',params=q).json()
    r=post(client,rid,'/merge',{'name':'other'})
    assert r['kind']=='conflict' and '<<<<<<< HEAD' in r['conflicts'][0]['markers']
    post(client,rid,'/commits',{'message':'blocked'},409)
    assert post(client,rid,'/merge/abort')==before
    assert before['head']==ours
    post(client,rid,'/merge/abort',None,409)


def test_health_unavailable(client):
    with patch.object(Rest, 'Session') as session:
        session.return_value.__enter__.return_value.execute.side_effect = OperationalError('SELECT 1',{},Exception('offline'))
        assert client.get('/health').status_code == 503


def test_metrics(client):
    def samples():
        r=client.get('/metrics')
        assert r.status_code==200 and 'text/plain' in r.headers['content-type']
        return {(s.name,tuple(sorted(s.labels.items()))):s.value for f in text_string_to_metric_families(r.text) for s in f.samples}
    before=samples()
    client.get('/repos/999999')
    client.get('/repos/999998')
    after=samples()
    key=('http_requests_total',tuple(sorted({'method':'GET','handler':'/repos/{repo_id}','status':'404'}.items())))
    assert after[key]-before.get(key,0)==2
    key=('http_request_duration_seconds_count',tuple(sorted({'method':'GET','handler':'/repos/{repo_id}'}.items())))
    assert after[key]-before.get(key,0)==2
    assert not any('999999' in str(k) for k in after)
