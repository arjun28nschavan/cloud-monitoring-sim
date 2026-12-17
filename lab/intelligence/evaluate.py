"""Deterministic synthetic holdout check. Run with python -m lab.intelligence.evaluate."""
from random import Random
from .model import Detector, baseline

def evaluate(count=100):
    model = Detector()
    rng = Random(134)
    for scenario in ('normal','slow','errors'):
        windows = []
        for rows in baseline(900, count):
            lag = 0
            for i,row in enumerate(rows):
                row[2] = 200
                if scenario=='errors' and i in (3,7,10):
                    row[2] = 500
                if scenario=='slow' and i>=9:
                    added = rng.uniform(1000,3000)
                    row[1] += added
                    lag += added
                row[0] += lag
            windows.append(model.score(rows))
        outliers = sum(item['unusual'] for item in windows)
        alerts = sum(item['kind']!='normal' for item in windows)
        print(f'{scenario}: {outliers}/{count} ML outliers, {alerts}/{count} operational alerts')

if __name__=='__main__':
    evaluate()
