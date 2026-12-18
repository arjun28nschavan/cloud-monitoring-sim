import os
import unittest
from unittest.mock import patch
from lab.intelligence import main
from lab.intelligence.model import baseline
from lab.intelligence.pipeline import Pipeline, explanation


class IncidentTests(unittest.TestCase):
    def setUp(self):
        with patch.dict(os.environ, {}, clear=True):
            self.p = Pipeline(':memory:')
        self.addCleanup(self.p.db.close)
        self.addCleanup(self.p.pool.shutdown)
        self.rows = next(baseline(7,1))

    def test_windows(self):
        self.p.ingest(self.rows[:11])
        self.assertIsNone(self.p.latest)
        self.p.ingest(self.rows)
        self.assertFalse(self.p.latest['unusual'])
        self.rows[-1][0] += 2000
        self.rows[-1][1] += 2000
        self.p.ingest(self.rows)
        self.assertEqual(self.p.latest['kind'], 'latency')
        self.assertTrue(self.p.latest['unusual'])
        self.p.ingest(self.rows)
        self.assertEqual(len(self.p.history()),2)
        self.assertEqual(len(self.p.events),1)

    def test_error_rule_and_retention(self):
        self.rows[-1][2]=self.rows[-2][2]=500
        self.p.ingest(self.rows)
        self.assertEqual(self.p.latest['kind'],'errors')
        self.assertEqual(self.p.latest['error_pct'],16.67)
        self.p.ingest([[t+3700000,ms,200] for t,ms,status in self.rows])
        self.assertEqual(len(self.p.history()),1)
        self.assertEqual(self.p.latest['kind'],'normal')

    def test_private_credentials(self):
        self.p.ingest(self.rows)
        with patch.object(main,'pipeline',self.p):
            client=main.web.test_client()
            for path in ('/','/incidents','/incidents/data','/incidents/windows.csv'):
                r=client.get(path)
                self.addCleanup(r.close)
                self.assertEqual(r.status_code,200)
                self.assertNotIn(b'GROQ_API_KEY',r.data)
            self.assertIn(b'p95_ms',r.data)
            self.assertEqual(client.post('/scenario/slow').status_code,400)

    def test_notification_cooldown(self):
        self.p.states['Telegram']='ready'
        with patch('lab.intelligence.pipeline.telegram') as send:
            self.rows[-1][2]=self.rows[-2][2]=500
            self.p.ingest(self.rows)
            self.p.ingest([[t+15000,ms,200] for t,ms,status in self.rows])
            self.p.ingest([[t+30000,ms,status] for t,ms,status in self.rows])
            self.p.pool.shutdown()
            send.assert_called_once()

    @patch.dict(os.environ, {'GROQ_API_KEY':'test-only'})
    @patch('lab.intelligence.pipeline.remote')
    def test_numeric_evidence(self, remote):
        self.rows[-1][2]=self.rows[-2][2]=500
        row = self.p.model.score(self.rows)
        remote.return_value={'choices':[{'message':{'content':'Check the error switch.'}}]}
        self.assertIn('16.7%', explanation(row))
        remote.return_value={'choices':[{'message':{'content':'This exceeds 0.62%.'}}]}
        with self.assertRaises(ValueError):
            explanation(row)
