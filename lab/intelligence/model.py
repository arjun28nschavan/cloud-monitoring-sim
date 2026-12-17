"""Reproducible baseline for the synthetic /work service, not a production model."""
from random import Random
from statistics import mean
from math import ceil
from sklearn.ensemble import IsolationForest

WINDOW = 12
FEATURES = ['mean_ms', 'p95_ms', 'error_pct', 'requests_per_s']

def features(rows):
    elapsed = max(0.001, (rows[-1][0] - rows[0][0]) / 1000)
    delays = sorted(row[1] for row in rows)
    return dict(zip(FEATURES, [
        round(mean(delays), 2),
        round(delays[ceil(.95 * len(rows)) - 1], 2),
        round(100 * sum(r[2] >= 500 for r in rows) / len(rows), 2),
        round((len(rows)-1)/elapsed, 3)
    ]))


def baseline(seed, count):
    rng = Random(seed)
    for _ in range(count):
        rows = []
        t = 0
        # Vary load, scheduling jitter and occasional isolated failures.
        for i in range(WINDOW):
            ms = rng.uniform(50, 200) + rng.expovariate(.2)
            t += 350 + ms + rng.uniform(0, 12)
            rows.append([t, ms, 500 if rng.random() < .012 else 200])
        yield rows


class Detector:
    def __init__(self):
        training = [list(features(w).values()) for w in baseline(42, 512)]
        self.model = IsolationForest(n_estimators=64, contamination=.02,
                                     random_state=42, n_jobs=1).fit(training)

    def score(self, rows):
        if len(rows) < WINDOW:
            return None
        metrics = features(rows[-WINDOW:])
        score = -float(self.model.score_samples([list(metrics.values())])[0])
        threshold = -float(self.model.offset_)
        unusual = score > threshold
        # Page only on material degradation or repeated failures. An all-500
        # burst must still alert when latency and throughput look normal.
        reason = 'normal'
        if metrics['error_pct'] >= 16:
            reason = 'errors'
        elif unusual and metrics['p95_ms'] > 650:
            reason = 'latency'
        return dict(**metrics, score=round(score, 5), threshold=round(threshold, 5),
                    unusual=unusual, kind=reason, timestamp=int(rows[-1][0]))
