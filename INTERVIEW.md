# Cloud monitoring interview demo

[Open the lab](https://cloud-monitoring-sim.vercel.app/) a minute before sharing your screen. Keep this tab visible so the dashboard keeps polling. Use the original screenshots as a clearly labeled backup if the network fails.

## A two-minute walkthrough

1. **Baseline.** Point to the live request samples, throughput and p95. Explain that one sequential client calls Flask's /work handler with a 350 ms pause. The handler normally waits 50–200 ms. Throughput depends on both waits.
2. **Latency spike.** Click Latency spike. The handler adds 1–3 seconds to each request. Point to individual outliers, then the rising histogram-based p95 and falling throughput. A slow operation can still return HTTP 200.
3. **Errors.** Click 30% errors. Read an ERROR entry in the log panel and compare it with the 5xx chart. Each request has a 0.3 failure probability. The observed fraction is random and diluted by normal traffic in the same 60-second window.
4. **Recovery.** Click Normal or let the 25-second timer expire. An in-flight request may still finish slowly. New requests recover first. The 60-second rolling metrics take longer to settle.
5. **Explain a limitation.** The public lab runs the services in a single temporary container. The original Docker Compose project separates them. Replicas can have different histories. There is no durable incident store, notification service or production SLO.

## Where to focus

- **Cloud and DevOps** — Trace a metric from Flask to Prometheus and a log from the app file through Promtail to Loki. Both appear through Grafana. Explain how local Compose handles a process exit. Use local Docker for actual crash testing.
- **Data engineering** — Explain event timestamps, histogram buckets, grouping and rolling windows. Run the sample CSV command in README.md. The detector excludes the current value from its baseline.
- **AI engineering** — Show the statistical baseline and its limitations. It can flag a sudden change and then adapt to a sustained incident. It is not a trained ML model. A useful next experiment is a time-ordered evaluation against labeled fault windows, measuring precision, recall and detection delay.

## Improvements to prioritize

1. Replace the retired Promtail agent with Grafana Alloy. Verify log labels survive the migration.
2. Add a sustained error alert with a minimum traffic threshold and test it against a controlled fault.
3. Export timestamped metrics to partitioned Parquet, record incident windows, and compare a robust median-based detector against the rolling z-score.
4. For longer demonstrations, use a persistent Linux VM with authenticated Grafana, retention limits and a cost budget. Keep exporters and chaos endpoints private.
