"""Build a local hourly snapshot from the monitoring Supabase project."""
import argparse
from datetime import datetime, timezone, timedelta
import json
import os
import sqlite3
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import pandas as pd

SOURCE = "https://ggqcclapgkuygnnckgzq.supabase.co"
FIELDS = ["observed_at", "kind", "p95_ms", "error_pct", "score"]


def extract():
    if os.environ['MONITOR_DB_URL'].rstrip('/') != SOURCE:
        raise ValueError("Unexpected monitoring project")
    end = datetime.now(timezone.utc)
    cursor = (end - timedelta(days=7)).isoformat()
    while True:
        params = [('select', ','.join(FIELDS)), ('order', 'observed_at.asc'),
                  ('observed_at', 'gt.' + cursor), ('observed_at', 'lte.' + end.isoformat()),
                  ('limit', 500)]
        req = Request(SOURCE + '/rest/v1/monitor_windows?' + urlencode(params),
                      headers={'apikey': os.environ['MONITOR_DB_KEY']})
        with urlopen(req, timeout=20) as resp:
            batch = json.load(resp)
        if not batch:
            return
        yield from batch
        cursor = batch[-1]['observed_at']


def load(rows, db):
    frame = pd.DataFrame(rows, columns=FIELDS)
    if frame.empty:
        raise ValueError("No data, keeping previous report")
    frame['observed_at'] = pd.to_datetime(frame.observed_at, utc=True, format='ISO8601')
    for field in FIELDS[2:]:
        frame[field] = pd.to_numeric(frame[field], errors='raise')
    if (frame.isna().any().any() or frame[FIELDS[2:]].isin([float('inf'), -float('inf')]).any().any()
            or not frame.kind.isin(['normal', 'errors', 'latency']).all()
            or not frame.error_pct.between(0, 100).all() or (frame.p95_ms < 0).any()):
        raise ValueError("Invalid monitoring window")
    frame = frame.drop_duplicates('observed_at', keep='last')
    frame['hour_utc'] = frame.observed_at.dt.strftime('%Y-%m-%dT%H:00:00Z')
    frame.drop(columns='observed_at').to_sql('staging', db, if_exists='replace', index=False)
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS hourly (
            hour_utc TEXT PRIMARY KEY, windows INTEGER, latency_windows INTEGER,
            error_windows INTEGER, peak_p95_ms REAL, mean_window_error_pct REAL, max_score REAL)""")
        db.execute('DELETE FROM hourly')
        db.execute("""INSERT INTO hourly SELECT hour_utc, COUNT(*), SUM(kind='latency'),
                   SUM(kind='errors'), MAX(p95_ms), AVG(error_pct), MAX(score)
                   FROM staging GROUP BY hour_utc""")
        db.execute('DROP TABLE staging')
    return pd.read_sql_query('SELECT * FROM hourly ORDER BY hour_utc', db)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--csv', help='Use a downloaded incident windows CSV offline')
    args = parser.parse_args()
    source = pd.read_csv(args.csv).rename(columns={'utc': 'observed_at'}).to_dict('records') if args.csv else extract()
    with sqlite3.connect('monitor-hourly.db') as conn:
        report = load(source, conn)
        report.to_csv('hourly.csv', index=False)
        print(int(report.windows.sum()), 'unique windows in', len(report), 'UTC hours')
