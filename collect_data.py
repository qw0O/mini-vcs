"""Controlled benchmark of actual version-control kernels; isolated object store."""
import random
import tempfile
from pathlib import Path
from time import perf_counter
import pandas as pd
import storage
from diff_engine import MyersDiff
from merge_engine import ThreeWayMerger


def collect():
    rng = random.Random(42)
    rows = []
    original = storage.DATA
    with tempfile.TemporaryDirectory(prefix='vcs-bench-') as temp:
        storage.DATA = Path(temp)
        try:
            for i in range(1000):
                core = ('T1', 'T2', 'T3')[i % 3]
                files, lines = rng.randint(1, 12), rng.randint(30, 240)
                edits = 0 if core == 'T1' else rng.randint(1, min(24, lines//3))
                blocks = [[f'{i}-{j}-{k:03d} original line\n' for k in range(lines)] for j in range(files)]
                left, right = [], []
                for block in blocks:
                    l, r = block.copy(), block.copy()
                    for k in range(edits):
                        l[k] = f'left {k}\n'
                        r[-k-1] = f'right {k}\n'
                    left.append(l)
                    right.append(r)
                texts = [''.join(b) for b in blocks]
                ltexts = [''.join(b) for b in left]
                rtexts = [''.join(b) for b in right]
                timings = []
                for rep in range(3):
                    if core == 'T1':
                        store = storage.ObjectStore(i*3+rep+1)
                    start = perf_counter()
                    if core == 'T1':
                        for s in texts:
                            store.put(s.encode('utf-8'))
                    elif core == 'T2':
                        for a,b in zip(blocks,left):
                            MyersDiff().compute(a,b)
                    else:
                        for a,b,c in zip(texts,ltexts,rtexts):
                            _, conflict = ThreeWayMerger.merge3(a,b,c)
                            assert not conflict
                    timings.append((perf_counter()-start)*1000)
                rows.append(dict(sample_id=i, core=core, files=files, lines_per_file=lines,
                                 edits_per_file=edits, duration_ms=round(sorted(timings)[1],6)))
                if (i+1)%100 == 0:
                    print(f'Collected {i+1}/1000', flush=True)
        finally:
            storage.DATA = original
    root = Path(__file__).resolve().parent/'ml_artifacts'
    root.mkdir(exist_ok=True)
    pd.DataFrame(rows).to_csv(root/'dataset.csv',index=False)
    print('DATASET READY: 1000 measured workloads')


if __name__ == '__main__':
    collect()
