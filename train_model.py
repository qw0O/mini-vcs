"""Fit per-core linear regressions, evaluate held-out samples, save JSON."""
import json
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression
from sklearn.model_selection import train_test_split
from sklearn.metrics import r2_score, mean_absolute_error, mean_squared_error
ROOT = Path(__file__).resolve().parent/'ml_artifacts'
FEATURES = ['files','lines_per_file','edits_per_file','total_lines','edit_work']


def design(df):
    x = df[['files','lines_per_file','edits_per_file']].copy()
    x['total_lines'] = x.files*x.lines_per_file
    x['edit_work'] = x.files*x.edits_per_file**2
    return x[FEATURES]


def train():
    df = pd.read_csv(ROOT/'dataset.csv')
    assert len(df)==1000 and df.sample_id.is_unique and not df.isna().any().any()
    assert (df.duration_ms>0).all()
    models, predictions = {}, []
    for core,g in df.groupby('core',sort=True):
        x,y = design(g),g.duration_ms
        xt,xv,yt,yv = train_test_split(x,y,test_size=.2,random_state=42)
        model = LinearRegression().fit(xt,yt)
        def evaluate(a,b):
            p = np.maximum(model.predict(a),0)
            return dict(r2=float(r2_score(b,p)),mae_ms=float(mean_absolute_error(b,p)),rmse_ms=float(mean_squared_error(b,p)**.5))
        p = np.maximum(model.predict(xv),0)
        radius = float(np.quantile(np.abs(yt-np.maximum(model.predict(xt),0)),.9))
        models[core] = dict(intercept=float(model.intercept_),coefficients=dict(zip(FEATURES,map(float,model.coef_))),train_n=len(xt),test_n=len(xv),train=evaluate(xt,yt),test=evaluate(xv,yv),residual_p90_ms=radius)
        for idx,est,actual in zip(xv.index,p,yv):
            predictions.append(dict(core=core,sample_id=int(g.loc[idx,'sample_id']),actual_ms=float(actual),predicted_ms=float(est)))
        print(f'{core}: train={len(xt)} test={len(xv)} R2={models[core]["test"]["r2"]:.4f} MAE={models[core]["test"]["mae_ms"]:.3f} ms RMSE={models[core]["test"]["rmse_ms"]:.3f} ms')
    data = dict(features=FEATURES,source='Controlled measured kernel workloads; not full HTTP latency',sample_count=len(df),seed=42,models=models)
    (ROOT/'model.json').write_text(json.dumps(data,indent=2),encoding='utf-8')
    pd.DataFrame(predictions).to_csv(ROOT/'holdout.csv',index=False)
    print('MODEL READY')


if __name__ == '__main__':
    train()
