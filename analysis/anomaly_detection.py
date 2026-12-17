"""Analyze a time-ordered metric export without including spikes in their own baseline."""
import argparse
from pathlib import Path
import sys

import pandas as pd

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lab.detector import scores


def detect_anomalies(df, column, window, threshold):
    result = df.copy()
    values = pd.to_numeric(result[column], errors="raise").astype(float)
    fields = ["rolling_mean", "rolling_std", "z_score", "is_anomaly"]
    result[fields] = pd.DataFrame(list(scores(values, window, threshold)),
                                  columns=fields, index=result.index)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("csv_path", type=Path)
    parser.add_argument("--column", default="value")
    parser.add_argument("--window", type=int, default=3)
    parser.add_argument("--threshold", type=float, default=2.0)
    args = parser.parse_args()
    path = args.csv_path
    try:
        df = pd.read_csv(path)
        if df.empty or "timestamp" not in df or args.column not in df:
            parser.error("Provide a nonempty CSV with timestamp and the selected metric")
        if not pd.to_datetime(df.timestamp, utc=True).is_monotonic_increasing:
            parser.error("Sort timestamps in ascending order")
        result = detect_anomalies(df, args.column, args.window, args.threshold)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    anomalies = result[result.is_anomaly]
    print(f"Analyzed {len(result)} points, found {len(anomalies)} anomalies.")
    if not anomalies.empty:
        print(anomalies[["timestamp", args.column, "z_score"]].to_string(index=False))
    output = path.with_name(path.stem + "_annotated.csv")
    result.to_csv(output, index=False)
    print(f"Output written to {output}")


if __name__ == "__main__":
    main()
