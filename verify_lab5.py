"""Smoke test of the running Docker application, no repository mutations."""
import json
from urllib.request import Request, urlopen
from urllib.error import HTTPError

BASE='http://127.0.0.1:8000'
for core,edits in [('T1',0),('T2',12),('T3',12)]:
    body=dict(core=core,files=6,lines_per_file=120,edits_per_file=edits)
    req=Request(BASE+'/predict',data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})
    with urlopen(req,timeout=10) as response:
        d=json.load(response)
        assert response.status==200 and d['core']==core and d['predicted_ms']>=0
        print(f'{core}: HTTP 200 | forecast={d["predicted_ms"]} ms | what-if={d["what_if"]}')
try:
    req=Request(BASE+'/predict',data=b'{"core":"T2","files":99,"lines_per_file":120,"edits_per_file":12}',headers={'Content-Type':'application/json'})
    urlopen(req,timeout=10)
except HTTPError as exc:
    assert exc.code==422
    print('Invalid request: HTTP 422')
else:
    raise AssertionError('Invalid request accepted')
with urlopen(BASE+'/twin/live',timeout=10) as response:
    print('Prometheus:',json.load(response))
print('LAB5 PREDICTION PASSED')
