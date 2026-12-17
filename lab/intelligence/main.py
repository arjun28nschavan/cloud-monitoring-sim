"""Add incident routes without altering the original dashboard or its API."""
import logging
from pathlib import Path
import threading
import time
from flask import jsonify, send_from_directory, Response
from lab import server
from .pipeline import Pipeline

web = server.web
pipeline = None


@web.get('/incidents')
def incidents():
    return send_from_directory(Path(__file__).resolve().parent, 'incidents.html')


@web.get('/incidents/data')
def data():
    if pipeline is None:
        return jsonify(status='starting'), 503
    return jsonify(**pipeline.view(), mode=server.mode,
                   remaining=max(0, round(server.expiry-time.monotonic())),
                   samples=len(server.samples))


@web.get('/incidents/windows.csv')
def download():
    if pipeline is None:
        return '', 503
    return Response(pipeline.export(), content_type='text/csv; charset=utf-8',
                    headers={'Content-Disposition':'attachment; filename=monitor-windows.csv'})


def collect():
    global pipeline
    pipeline = Pipeline('/tmp/incident-windows.db')
    while True:
        try:
            pipeline.ingest(list(server.samples))
        except Exception as exc:
            logging.warning('Window skipped (%s)', type(exc).__name__)
        time.sleep(3)


if __name__=='__main__':
    threading.Thread(target=collect,daemon=True).start()
    server.boot()
