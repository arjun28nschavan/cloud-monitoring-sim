import json
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import yaml

from app.app import app, STATE
from analysis.anomaly_detection import detect_anomalies


class MonitoringTests(unittest.TestCase):
    def setUp(self):
        self.c = app.test_client()
        STATE.update(slow=False, error_rate=0.)

    def test_app(self):
        self.assertEqual(self.c.get('/health').json['status'], 'healthy')
        self.assertEqual(self.c.get('/').status_code, 200)
        with patch('app.app.time.sleep') as wait:
            self.assertEqual(self.c.get('/work').status_code, 200)
            self.assertLessEqual(wait.call_args.args[0], .2)
            self.c.get('/chaos/slow/on')
            self.c.get('/work')
            self.assertGreaterEqual(wait.call_args.args[0], 1.)
            self.c.get('/chaos/slow/off')
            self.c.get('/chaos/errors/1')
            self.assertEqual(self.c.get('/work').status_code, 500)
            self.c.get('/chaos/errors/0.0')
            self.assertEqual(self.c.get('/work').status_code, 200)
        metrics = self.c.get('/metrics').text
        self.assertIn('app_request_latency_seconds_bucket', metrics)
        self.assertIn('app_requests_total{endpoint="/work",status="500"}', metrics)

    def test_invalid_controls(self):
        for path in ('slow/maybe', 'errors/1.2'):
            self.assertEqual(self.c.get('/chaos/' + path).status_code, 400)

    def test_data(self):
        data = pd.read_csv('analysis/test_metrics.csv')
        self.assertEqual(detect_anomalies(data, 'value', 3, 2).is_anomaly.tolist(),
                         [False]*4 + [True, False, False])
        data = pd.DataFrame({'value':[1,1,1,1,3]})
        self.assertTrue(detect_anomalies(data, 'value', 3, 2).is_anomaly.iloc[-1])
        with self.assertRaises(ValueError):
            detect_anomalies(data, 'value', 1, 2)

    def test_provisioning(self):
        for path in Path('.').rglob('*.yml'):
            self.assertIsInstance(yaml.safe_load(path.read_text()), dict)
        root = Path('grafana/provisioning')
        sources = yaml.safe_load((root/'datasources/datasources.yml').read_text())
        uids = {s['uid'] for s in sources['datasources']}
        panels = json.loads((root/'dashboards/app-overview.json').read_text())['panels']
        for panel in panels:
            self.assertIn(panel['datasource']['uid'], uids)
        self.assertEqual(len(panels), 5)
