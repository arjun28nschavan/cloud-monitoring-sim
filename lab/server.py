"""Single-instance interview lab. Only the fixed dashboard API is public."""
import json, logging, os, secrets, subprocess, threading, time
from collections import deque
from logging.handlers import RotatingFileHandler
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen
from concurrent.futures import ThreadPoolExecutor
from flask import Flask, jsonify, request, send_from_directory
from waitress import serve
from app.app import app, STATE, log
from lab.detector import scores

web = Flask(__name__, static_folder=None, root_path=str(Path(__file__).resolve().parent))
web.config['MAX_CONTENT_LENGTH'] = 256
pool = ThreadPoolExecutor(max_workers=6)
children = {}
samples = deque(maxlen=100)
lock = threading.Lock()
mode, expiry = 'normal', 0
root = 'http://127.0.0.1:3000/api/'
cache = {'panels': [], 'services': {}, 'logs': []}
start = time.monotonic()

def read(url):
    with urlopen(url, timeout=3) as response:
        return json.load(response)

def run():
    global mode
    # All generated load is local, bounded and independent of visitor count.
    with app.test_client() as client:
        while True:
            with lock:
                if expiry <= time.monotonic() and mode != 'normal':
                    change('normal')
            t = time.monotonic()
            result = client.get('/work')
            samples.append([int(time.time()*1000), round((time.monotonic()-t)*1000,1),result.status_code])
            time.sleep(.35)

def change(name):
    global mode, expiry
    mode = name
    expiry = time.monotonic()+25 if name != 'normal' else 0
    STATE.update(slow=name=='slow',error_rate=.3 if name=='errors' else 0.)
    log.warning('Scenario: %s', name)

def series(panel):
    source=panel['datasource']['uid']
    path='loki/api/v1/query_range' if source=='Loki' else 'api/v1/query_range'
    now=int(time.time())
    params={'query':panel['targets'][0]['expr'],'start':now-180,'end':now}
    if source=='Loki':
        params.update(limit=14,start=str((now-180)*10**9),end=str(now*10**9))
    else:
        params['step']=2
    url=root+'datasources/proxy/uid/'+source+'/'+path+'?'+urlencode(params)
    try:
        results=read(url)['data']['result']
        if source=='Loki':
            return [[int(t)//1000000,line] for row in results for t,line in row['values']][:14]
        return [[t*1000,float(v)] for row in results for t,v in row['values'] if v not in ('NaN','+Inf','-Inf')]
    except Exception as e:
        logging.warning('Panel %s: %s',panel['id'],e)
        return []

def collect():
    global cache
    while True:
        try:
            panels=read(root+'dashboards/uid/app-overview')['dashboard']['panels']
            data=list(pool.map(series,panels))
            cache={'panels':data[:4], 'logs':data[4], 'queries':[p['targets'][0]['expr'] for p in panels],
                   'services':{'Grafana':True,'Prometheus':bool(data[0]),'Loki':bool(data[4]),'Node exporter':bool(data[3])}}
        except Exception as e:
            logging.warning('Waiting for dashboard: %s',e)
        time.sleep(3)

@web.after_request
def headers(response):
    response.headers['Cache-Control']='no-store'
    response.headers['X-Content-Type-Options']='nosniff'
    return response

@web.get('/')
def home():
    return send_from_directory(web.root_path,'index.html')

@web.post('/scenario/<name>')
def scenario(name):
    if name not in ('normal','slow','errors') or request.headers.get('X-Lab')!='1':
        return '',400
    with lock:
        change(name)
    return jsonify(mode=name)

@web.get('/snapshot')
def snapshot():
    rows=list(samples)
    flags=list(scores([row[1] for row in rows],20,3))
    return jsonify(**cache, mode=mode, remaining=max(0,round(expiry-time.monotonic())),
                   age=int(time.monotonic()-start), processes={k:p.poll() is None for k,p in children.items()},
                   samples=[r+[s[-1]] for r,s in zip(rows,flags)])

def boot():
    handler=RotatingFileHandler('/tmp/work.log',maxBytes=1500000,backupCount=1)
    handler.setFormatter(logging.Formatter('%(levelname)s  %(message)s'))
    log.addHandler(handler)
    log.propagate=False
    os.environ.update(GF_PATHS_DATA='/tmp/grafana',GF_PATHS_PLUGINS='/tmp/plugins',
        GF_PATHS_LOGS='/tmp/logs',GF_PATHS_PROVISIONING='/sim/provisioning',
        GF_SERVER_HTTP_ADDR='127.0.0.1',GF_AUTH_ANONYMOUS_ENABLED='true',
        GF_AUTH_ANONYMOUS_ORG_ROLE='Viewer',GF_SECURITY_ADMIN_PASSWORD=secrets.token_hex(32),
        GF_ANALYTICS_REPORTING_ENABLED='false',GF_ANALYTICS_CHECK_FOR_UPDATES='false',
        GF_PLUGINS_PREINSTALL_DISABLED='true',GF_LOG_LEVEL='warn')
    for key,cmd in {
        'Prometheus':'prometheus --config.file=prometheus.yml --storage.tsdb.path=/tmp/prom --storage.tsdb.retention.time=30m --web.listen-address=127.0.0.1:9090',
        'Loki':'loki -config.file=loki-config.yml',
        'Promtail':'promtail -config.file=lab/promtail.yml',
        'Node exporter':'node_exporter --web.listen-address=127.0.0.1:9100 --collector.disable-defaults --collector.cpu',
        'Grafana':'/usr/share/grafana/bin/grafana server --homepath=/usr/share/grafana'
    }.items():
        children[key]=subprocess.Popen(cmd.split())
    threading.Thread(target=serve,args=(app,),kwargs=dict(host='127.0.0.1',port=5000),daemon=True).start()
    for target in (run,collect):
        threading.Thread(target=target,daemon=True).start()
    serve(web,host='0.0.0.0',port=int(os.getenv('PORT','80')))

if __name__=='__main__':
    boot()
