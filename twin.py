"""Read-only performance twin. Model parameters are plain JSON, not executable pickle."""
import csv
import json
import os
from pathlib import Path
from typing import Literal
from urllib.parse import urlencode
from urllib.request import urlopen
from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field, model_validator

ROOT = Path(__file__).resolve().parent / 'ml_artifacts'
router = APIRouter(tags=['Digital twin'])


class Workload(BaseModel):
    core: Literal['T1','T2','T3']
    files: int = Field(ge=1, le=12, strict=True)
    lines_per_file: int = Field(ge=30, le=240, strict=True)
    edits_per_file: int = Field(ge=0, le=24, strict=True)

    @model_validator(mode='after')
    def valid_edits(self):
        if self.core == 'T1' and self.edits_per_file != 0:
            raise ValueError('T1 uses edits_per_file=0')
        if self.core != 'T1' and not 1 <= self.edits_per_file <= self.lines_per_file//3:
            raise ValueError('T2/T3 require 1..min(24, lines_per_file//3) edits')
        return self


def read_model():
    try:
        return json.loads((ROOT/'model.json').read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        raise HTTPException(503, 'Model unavailable: run collect_data.py and train_model.py') from exc


def estimate(body, model):
    features = dict(files=body.files, lines_per_file=body.lines_per_file, edits_per_file=body.edits_per_file,
                    total_lines=body.files*body.lines_per_file, edit_work=body.files*body.edits_per_file**2)
    return max(0., model['intercept']+sum(model['coefficients'][k]*v for k,v in features.items()))


@router.post('/predict')
def predict(body: Workload):
    m = read_model()['models'][body.core]
    value = estimate(body,m)
    radius = m['residual_p90_ms']
    bigger = body.model_copy(update={'files':min(12,body.files+1)})
    comparison = estimate(bigger,m)
    advice = ('Estimate is uncertain: low held-out R²; measure this workload before decisions.' if m['test']['r2']<.6 else
              'Estimate applies to the benchmark range; measure the real deployment before decisions.')
    return dict(core=body.core, predicted_ms=round(value,4), empirical_range_ms=[round(max(0,value-radius),4),round(value+radius,4)],
                what_if=dict(files=bigger.files,predicted_ms=round(comparison,4)), test_quality=m['test'],
                scope='Kernel benchmark only; not HTTP latency or production SLA.', advice=advice)


@router.get('/twin/model')
def model_info():
    result = read_model()
    with (ROOT/'holdout.csv').open(encoding='utf-8') as stream:
        result['holdout'] = [{**row,'actual_ms':float(row['actual_ms']),'predicted_ms':float(row['predicted_ms'])} for row in csv.DictReader(stream)]
    return result


@router.get('/twin/live')
def live():
    endpoint = os.getenv('PROMETHEUS_URL','http://127.0.0.1:9090').rstrip('/')
    # Fixed query, no user-controlled URL or PromQL.
    query = 'histogram_quantile(0.95, sum by (le,handler) (rate(http_request_duration_seconds_bucket{handler=~"/add|/commits|/diff|/merge"}[5m])))'
    try:
        with urlopen(endpoint+'/api/v1/query?'+urlencode({'query':query}),timeout=3) as response:
            series = json.load(response)['data']['result']
        return {'available':True,'p95_seconds':{s['metric']['handler']:float(s['value'][1]) for s in series if s['value'][1] not in ('NaN','+Inf','-Inf')},'note':'Live HTTP latency; not the kernel training target.'}
    except (OSError, ValueError, KeyError):
        return {'available':False,'p95_seconds':{},'note':'Prometheus unavailable; prediction still works.'}


@router.get('/twin',response_class=HTMLResponse)
def page():
    return (Path(__file__).resolve().parent/'twin.html').read_text(encoding='utf-8')
