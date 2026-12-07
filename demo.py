"""Run against the actual HTTP server; prints reproducible evidence."""
import json
from urllib.request import Request, urlopen
from uuid import uuid4

BASE = 'http://127.0.0.1:8000'


def call(method, path, data=None):
    body = json.dumps(data).encode() if data is not None else None
    with urlopen(Request(BASE + path, data=body, method=method,
                         headers={'Content-Type': 'application/json'}), timeout=15) as response:
        result = json.loads(response.read())
        print(f'{method} {path} -> {response.status}: {json.dumps(result, ensure_ascii=False)}')
        return result


def main():
    call('GET', '/health')
    rid = call('POST', '/repos', {'name': 'lab3-' + uuid4().hex[:8]})['id']
    def op(path, data=None, method='POST'):
        return call(method, path + f'?repo_id={rid}', data)
    op('/add', {'files': {'demo.txt': 'first\nsecond\nthird\n'}})
    first = op('/commits', {'message': 'Initial'})['sha']
    op('/branches', {'name': 'feature'})
    op('/checkout', {'ref': 'feature'})
    op('/add', {'files': {'demo.txt': 'FIRST\nsecond\nthird\n'}})
    second = op('/commits', {'message': 'Change first line'})['sha']
    call('GET', f'/diff?repo_id={rid}&a={first}&b={second}')
    op('/checkout', {'ref': 'main'})
    assert op('/merge', {'name': 'feature'})['kind'] == 'fast-forward'
    op('/branches', {'name': 'conflict'})
    op('/add', {'files': {'demo.txt': 'MAIN\nsecond\nthird\n'}})
    ours = op('/commits', {'message': 'Main change'})['sha']
    op('/checkout', {'ref': 'conflict'})
    op('/add', {'files': {'demo.txt': 'OTHER\nsecond\nthird\n'}})
    op('/commits', {'message': 'Other change'})
    op('/checkout', {'ref': 'main'})
    assert op('/merge', {'name': 'conflict'})['kind'] == 'conflict'
    assert op('/merge/abort')['head'] == ours
    op('/tree', method='GET')
    print('DEMO PASSED')


if __name__ == '__main__':
    main()
