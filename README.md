# Cloud Infrastructure Monitoring and Deployment Simulation

[Live lab](https://cloud-monitoring-sim.vercel.app/) · [Incident analysis](https://cloud-monitoring-sim.vercel.app/incidents) · [ML walkthrough](INCIDENT_LAB.md) · [Original walkthrough](INTERVIEW.md)

Select **Latency spike** or **30% errors**, then watch the live samples, rolling metrics and logs. The shared scenario resets after 25 seconds. Allow a minute for the rolling charts to stabilize after a cold start.

The Vercel deployment uses Dockerfile.vercel. It runs the original Flask handler, Prometheus, Node Exporter, Grafana, Loki and Promtail in one temporary container. A public viewer reads the provisioned dashboard and runs its five fixed queries through Grafana. The Grafana interface and infrastructure endpoints stay private. The hosted workload calls the Flask handler in-process. Use Compose below to demonstrate separate services, the full Grafana UI, host stress and actual container restarts.

A self-contained, Docker-based simulation of a production environment: an app deployment with
full observability (metrics + logs), synthetic load generation, intentional fault injection, and
a basic Python-based anomaly detection script.

## Architecture

```
Flask /metrics + Node Exporter -> Prometheus -> Grafana
Flask log file -> Promtail -> Loki -> Grafana
CSV export -> rolling anomaly detector
```

- **app** — Flask API exposing `/work` (simulated business logic), `/metrics` (Prometheus format),
  and `/chaos/*` endpoints to deliberately inject latency or errors.
- **prometheus** — scrapes metrics from the app and node-exporter every 5s.
- **node-exporter** — host-level metrics (CPU, memory, disk).
- **loki + promtail** — Promtail tails the rotating app log and ships it to Loki. The Compose stack uses a shared volume without access to the Docker socket.
- **grafana** — dashboards over both Prometheus and Loki, auto-provisioned on startup.

## Prerequisites

- Docker and Docker Compose installed
- Ports 3000, 3100, 5000, 9090, 9100 free on your machine

## Setup

```bash
git clone https://github.com/arjun28nschavan/cloud-monitoring-sim.git
cd cloud-monitoring-sim
docker compose up -d --build
```

Check everything is running:

```bash
docker compose ps
```

## Accessing the stack

| Service     | URL                              | Notes                         |
|-------------|-----------------------------------|--------------------------------|
| App         | http://localhost:5000             | `/`, `/work`, `/health`        |
| Prometheus  | http://localhost:9090             | Query metrics, check targets   |
| Grafana     | http://localhost:3000             | login: `admin` / `admin`       |
| Loki        | http://localhost:3100/ready       | API only, view via Grafana     |

The "App overview" dashboard in Grafana is pre-loaded with request rate, error rate, p95 latency,
host CPU, and a live log panel.

## Generating traffic

```bash
# simple load loop
while true; do curl -s http://localhost:5000/work > /dev/null; sleep 0.2; done
```

Or use a proper load tool like `locust` or `hey` for higher, more realistic volume.

## Simulated incident scenarios

These are the kinds of scenarios worth writing up in your CV/portfolio as "troubleshooting"
evidence — each one is reproducible on demand using the chaos endpoints.

**1. Latency spike**
```bash
curl http://localhost:5000/chaos/slow/on
```
Watch the p95 latency panel in Grafana climb. Revert with `chaos/slow/off`.

**2. Elevated error rate**
```bash
curl http://localhost:5000/chaos/errors/0.3
```
30% of `/work` requests now return 500. Watch the error rate panel and cross-reference with the
log panel to see the corresponding `ERROR` log lines. Revert with `chaos/errors/0.0`.

**3. Container crash / recovery**
```bash
docker compose exec -T app python -c "import os, signal; os.kill(1, signal.SIGKILL)"
docker compose ps
```
Run this only on your local simulation after the app has been healthy for at least 10 seconds. Docker's restart policy should restart the process. Confirm the restart with `docker inspect app --format '{{.RestartCount}}'`. A fast restart may occur between scrapes.

**4. Resource exhaustion**
```bash
docker run --rm -it polinux/stress stress --cpu 4 --timeout 60s
```
Observe host CPU usage spike in the "Host CPU usage" panel.

For each scenario, document: what you saw in the dashboard, what you saw in the logs, and what
the fix/mitigation would be in a real environment. This writeup is the actual deliverable for
your CV — the dashboards are just the evidence.

## Basic anomaly detection

Use a time-ordered CSV with timestamp and value columns. The detector waits for a full window and excludes the current sample. The included example flags just the 2.85 spike. The web lab uses the same detector with a 20-request window and a threshold of three standard deviations.

```bash
python -m pip install -r requirements-test.txt
python -m unittest discover -s tests
python analysis/anomaly_detection.py analysis/test_metrics.csv --window 3 --threshold 2
```

## Tearing down

```bash
docker compose down -v
```

## Skills demonstrated

- Docker & Docker Compose multi-service orchestration
- Prometheus metrics instrumentation (custom app metrics via `prometheus_client`)
- Grafana dashboard design and provisioning-as-code
- Log aggregation with Loki/Promtail
- Fault injection and incident troubleshooting
- Basic statistical anomaly detection in Python

## Screenshots

### Normal traffic
![Normal traffic](screenshots/normal_traffic.png)

### Latency spike (chaos/slow/on)
![Latency spike](screenshots/latency_spike.png)

### Error rate spike (chaos/errors/0.3)
![Error rate](screenshots/error-rate.png)

### Container crash and recovery
![Crash recovery](screenshots/crash-recovery.png)
