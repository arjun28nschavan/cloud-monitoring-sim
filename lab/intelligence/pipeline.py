"""Bounded telemetry capture and optional server-side integrations."""
import csv
import io
import json
import logging
import os
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.request import Request, urlopen

from .model import Detector, WINDOW

log = logging.getLogger('lab.incidents')
FIELDS = ('timestamp','mean_ms','p95_ms','error_pct','requests_per_s',
          'score','threshold','unusual','kind')


def remote(url, data=None, headers=None):
    body = json.dumps(data).encode() if data is not None else None
    req = Request(url, data=body, headers={'Content-Type':'application/json',
                  'User-Agent':'cloud-monitoring-sim/1.0', **(headers or {})})
    with urlopen(req, timeout=12) as r:
        payload = r.read(150000)
        return json.loads(payload) if payload else None


def explanation(row):
    # Keep numeric evidence outside generative text: scores have no percent units.
    facts = {'incident':row['kind'], 'slow_request_present':row['p95_ms']>650,
             'server_errors_present':row['error_pct']>0}
    context = ('The ONLY source of server errors in this simulator is the independent random error '
               'switch. Latency injection never causes 5xx. Check ERROR logs against the '
               'scenario switch and return to Normal to verify recovery.'
               if row['kind']=='errors' else
               'The latency switch adds 1 to 3 seconds per request. Check the timing logs '
               'and compare with Normal mode. This switch cannot produce HTTP errors.')
    response = remote('https://api.groq.com/openai/v1/chat/completions', {
        'model':'openai/gpt-oss-20b', 'temperature':0.15, 'max_completion_tokens':650,
        'reasoning_effort':'low',
        'messages':[
            {'role':'system','content':'Give one likely cause and one verification step in under 40 words. '
             'Qualitative advice only. No digits, percentages, thresholds, counts or HTTP codes. Distinct incidents '
             'can overlap in the window. Do not attribute one fault to another. Plain text. '+context},
            {'role':'user','content':'Last 12 synthetic requests: '+json.dumps(facts)}
        ]}, {'Authorization':'Bearer '+os.environ['GROQ_API_KEY']})
    text = response['choices'][0]['message']['content'].strip()
    if not text or '%' in text or 'threshold' in text.lower() or any(c.isdigit() for c in text):
        raise ValueError('Unverified numeric claim')
    return alert_text(row).splitlines()[1] + ' ' + text[:700]


def alert_text(row):
    return (f"Cloud monitoring drill · {row['kind'].upper()}\n"
            f"Last 12 requests: p95 {row['p95_ms']:.0f} ms, HTTP 5xx {row['error_pct']:.1f}%.\n"
            "https://cloud-monitoring-sim.vercel.app/incidents")


def telegram(row):
    result = remote('https://api.telegram.org/bot'+os.environ['TELEGRAM_BOT_TOKEN']+'/sendMessage',
                    {'chat_id':os.environ['TELEGRAM_CHAT_ID'],'text':alert_text(row),
                     'disable_web_page_preview':True})
    if not result.get('ok'):
        raise RuntimeError('Telegram rejected the notification')


def archive(rows):
    url = os.environ['MONITOR_DB_URL'].rstrip('/') + '/rest/v1/rpc/store_windows'
    remote(url, {'batch':rows}, {'apikey':os.environ['MONITOR_DB_KEY']})


class Pipeline:
    def __init__(self, path):
        self.model = Detector()
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute("CREATE TABLE IF NOT EXISTS windows (t INTEGER PRIMARY KEY, payload TEXT NOT NULL)")
        self.lock = threading.RLock()
        self.pool = ThreadPoolExecutor(max_workers=3)
        self.latest = None
        self.events = []
        self.last = {}
        self.pending = []
        self.busy = set()
        self.states = {k:'ready' if all(os.getenv(n) for n in names) else 'off'
            for k,names in {'Groq':['GROQ_API_KEY'], 'Supabase':['MONITOR_DB_KEY','MONITOR_DB_URL'],
                            'Telegram':['TELEGRAM_BOT_TOKEN','TELEGRAM_CHAT_ID']}.items()}

    def submit(self, provider, key, delay, func, arg, event=None):
        now = time.monotonic()
        if self.states[provider]=='off' or provider in self.busy or now-self.last.get(key,-1e9)<delay:
            return
        self.last[key] = now
        self.busy.add(provider)
        self.states[provider] = 'pending'
        def task():
            try:
                result = func(arg)
                with self.lock:
                    if provider=='Groq':
                        event['analysis'] = result
                    elif provider=='Supabase':
                        self.pending = [r for r in self.pending if r['timestamp'] > arg[-1]['timestamp']]
                    self.states[provider]='ok'
            except Exception as exc:
                # HTTP exception strings can contain Telegram bot tokens.
                log.warning('%s failed (%s, HTTP %s)',provider,type(exc).__name__,getattr(exc,'code','n/a'))
                with self.lock:
                    self.states[provider]='retry later'
            finally:
                with self.lock:
                    self.busy.discard(provider)
        self.pool.submit(task)

    def ingest(self, rows):
        if len(rows)<WINDOW or (self.latest and rows[-1][0]<=self.latest['timestamp']):
            return
        item = self.model.score(rows)
        with self.lock, self.db:
            prior = self.latest
            self.latest = item
            self.db.execute('INSERT OR IGNORE INTO windows VALUES (?,?)',
                            (item['timestamp'],json.dumps(item)))
            self.db.execute('DELETE FROM windows WHERE t < ?', (item['timestamp']-3600000,))
            if self.states['Supabase']!='off':
                self.pending = (self.pending+[item])[-100:]
                self.submit('Supabase','batch',30,archive,list(self.pending))
            kind = item['kind']
            if kind=='normal' or (prior and prior['kind']==kind):
                return
            event = dict(item, message=alert_text(item), analysis=None)
            self.events = [event,*self.events[:9]]
            self.submit('Groq','explain-'+kind,90,explanation,item,event)
            self.submit('Telegram','message',300,telegram,item)

    def history(self, limit=120):
        with self.lock:
            items=self.db.execute('SELECT payload FROM windows ORDER BY t DESC LIMIT ?', (limit,)).fetchall()
        return [json.loads(row[0]) for row in reversed(items)]

    def view(self):
        with self.lock:
            return dict(latest=self.latest, history=self.history(), events=[dict(e) for e in self.events],
                        integrations=dict(self.states))

    def export(self):
        buf = io.StringIO()
        out = csv.DictWriter(buf, fieldnames=['utc',*FIELDS])
        out.writeheader()
        for row in self.history(1500):
            out.writerow(dict(row,utc=datetime.fromtimestamp(row['timestamp']/1000,timezone.utc).isoformat()))
        return buf.getvalue()
