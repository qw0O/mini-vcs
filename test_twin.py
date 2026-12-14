import pytest


@pytest.mark.parametrize('core,edits',[('T1',0),('T2',12),('T3',12)])
def test_predict(client,core,edits):
    response=client.post('/predict',json=dict(core=core,files=6,lines_per_file=120,edits_per_file=edits))
    assert response.status_code==200
    result=response.json()
    assert result['core']==core and result['predicted_ms']>=0
    assert result['empirical_range_ms'][0]<=result['predicted_ms']<=result['empirical_range_ms'][1]
    assert result['what_if']['files']==7


def test_reject_invalid(client):
    for body in [dict(core='T1',files=1,lines_per_file=30,edits_per_file=1),dict(core='T2',files=13,lines_per_file=30,edits_per_file=1),dict(core='T3',files=2,lines_per_file=30,edits_per_file=12)]:
        assert client.post('/predict',json=body).status_code==422


def test_model_and_page(client):
    m=client.get('/twin/model').json()
    assert m['sample_count']==1000 and len(m['holdout'])==201
    assert sum(v['train_n']+v['test_n'] for v in m['models'].values())==1000
    assert client.get('/twin').status_code==200


def test_live_unavailable(client,monkeypatch):
    monkeypatch.setenv('PROMETHEUS_URL','http://127.0.0.1:1')
    assert client.get('/twin/live').json()['available'] is False
