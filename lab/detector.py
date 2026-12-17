"""Shared by the CSV command and live latency panel."""
import math
from statistics import mean, stdev

def scores(values, window=3, threshold=2.0):
    if window < 2 or not math.isfinite(threshold) or threshold <= 0:
        raise ValueError("Use window >= 2 and a positive finite threshold")
    previous = []
    for value in values:
        if not math.isfinite(value):
            raise ValueError("Every metric must be finite")
        avg = spread = z = None
        unusual = False
        if len(previous) == window:
            avg, spread = mean(previous), stdev(previous)
            if spread:
                z = (value - avg) / spread
                unusual = abs(z) > threshold
            else:
                # A change from a perfectly flat baseline has no finite z-score.
                unusual = not math.isclose(value, avg, abs_tol=1e-12)
        yield avg, spread, z, unusual
        previous = previous[1-window:] + [value]
