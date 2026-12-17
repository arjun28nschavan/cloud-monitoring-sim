import time
import random
import logging
import os
from logging.handlers import RotatingFileHandler
from flask import Flask, jsonify
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST

app = Flask(__name__)

# Compose shares just the app log with Promtail, keeping Docker's socket private.
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s level=%(levelname)s msg="%(message)s"'
)
log = logging.getLogger("app")
if os.getenv("APP_LOG_FILE"):
    handler = RotatingFileHandler(os.environ["APP_LOG_FILE"], maxBytes=1500000, backupCount=1)
    handler.setFormatter(logging.Formatter("%(levelname)s  %(message)s"))
    log.addHandler(handler)

# --- Prometheus metrics ---
REQUEST_COUNT = Counter(
    "app_requests_total", "Total HTTP requests", ["endpoint", "status"]
)
REQUEST_LATENCY = Histogram(
    "app_request_latency_seconds", "Request latency in seconds", ["endpoint"]
)

# Toggle this via /chaos/* endpoints to simulate problems on demand
STATE = {"slow": False, "error_rate": 0.0}


@app.route("/")
def home():
    start = time.perf_counter()
    log.info("Handled request to /")
    REQUEST_COUNT.labels(endpoint="/", status="200").inc()
    REQUEST_LATENCY.labels(endpoint="/").observe(time.perf_counter() - start)
    return jsonify({"message": "Cloud monitoring sim app is running"})


@app.route("/work")
def work():
    """Simulated endpoint that does 'real' work - latency varies, can fail."""
    start = time.perf_counter()
    endpoint = "/work"

    # Simulated slow downstream call (e.g. DB query)
    base_delay = random.uniform(0.05, 0.2)
    if STATE["slow"]:
        base_delay += random.uniform(1.0, 3.0)
    time.sleep(base_delay)

    # Simulated random failure
    if random.random() < STATE["error_rate"]:
        log.error(f"Failed to process /work request, delay={base_delay:.2f}s")
        REQUEST_COUNT.labels(endpoint=endpoint, status="500").inc()
        REQUEST_LATENCY.labels(endpoint=endpoint).observe(time.perf_counter() - start)
        return jsonify({"error": "internal server error"}), 500

    log.info(f"Processed /work request in {base_delay:.2f}s")
    REQUEST_COUNT.labels(endpoint=endpoint, status="200").inc()
    REQUEST_LATENCY.labels(endpoint=endpoint).observe(time.perf_counter() - start)
    return jsonify({"status": "ok", "delay": round(base_delay, 2)})


@app.route("/health")
def health():
    return jsonify({"status": "healthy"})


@app.route("/metrics")
def metrics():
    return generate_latest(), 200, {"Content-Type": CONTENT_TYPE_LATEST}


# --- Chaos endpoints: use these to simulate incidents for your CV demo ---
@app.route("/chaos/slow/<state>")
def chaos_slow(state):
    if state.lower() not in ("on", "off"):
        return jsonify(error="Use on or off"), 400
    STATE["slow"] = state.lower() == "on"
    log.warning(f"Chaos: slow mode set to {STATE['slow']}")
    return jsonify({"slow": STATE["slow"]})


@app.route("/chaos/errors/<int:rate>")
@app.route("/chaos/errors/<float:rate>")
def chaos_errors(rate):
    if not 0 <= rate <= 1:
        return jsonify(error="Use a probability between 0 and 1"), 400
    STATE["error_rate"] = float(rate)
    log.warning(f"Chaos: error_rate set to {STATE['error_rate']}")
    return jsonify({"error_rate": STATE["error_rate"]})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
