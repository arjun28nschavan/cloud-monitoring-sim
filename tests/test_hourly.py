import sqlite3
import unittest
from analysis.hourly import load


class HourlyReport(unittest.TestCase):
    def test_snapshot(self):
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        row = dict(observed_at='2026-12-01T00:01:00Z', kind='errors',
                   error_pct=25, p95_ms=180, score=0.71)
        rows = [row, row, dict(row, observed_at='2026-12-01T05:32:00+05:30',
                               kind='latency', p95_ms=1200, error_pct=0)]
        for _ in range(2):
            report = load(rows, db)
            self.assertEqual(report.iloc[0].tolist(),
                             ['2026-12-01T00:00:00Z', 2, 1, 1, 1200, 12.5, 0.71])
        for invalid in ([], [dict(row, error_pct=101)]):
            with self.assertRaises(ValueError):
                load(invalid, db)
        self.assertEqual(db.execute('SELECT windows FROM hourly').fetchone(), (2,))
