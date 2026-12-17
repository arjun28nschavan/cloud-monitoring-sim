# Incident analysis

[Open incident analysis](https://cloud-monitoring-sim.vercel.app/incidents) · [Original dashboard](https://cloud-monitoring-sim.vercel.app/)

## Interview sequence

1. Open both pages about a minute before sharing your screen. Let the incident page collect 12 requests. Keep the demo visible.
2. Click **Latency spike**. Show the measured p95 and the Isolation Forest score crossing the amber line. The scenario adds one to three seconds of delay to each new request.
3. Read the latest incident. Groq suggests a hypothesis and a diagnostic check. Confirm the evidence in the original dashboard logs. If Groq is unavailable or cooling down the UI labels rule-based guidance.
4. Click **Normal**. Allow at least 12 more requests for the incident window to clear. The original Grafana queries average over a different interval of 60 seconds.
5. Select **30% errors**. Each request fails with that probability. The error rule triggers at two failures in the latest 12 requests even if the model misses the incident. Download the CSV and point to timestamps, derived metrics, model scores and alert categories.

## Technical details

The Python worker samples a rolling window every three seconds when fresh requests are available. It computes mean and nearest-rank p95 latency, error percentage and completion rate. With 12 values, nearest-rank p95 is the maximum. Scikit-learn fits a 64-tree Isolation Forest on 512 synthetic baseline windows at startup. The displayed score is the negative of score_samples. The threshold comes from 2% training contamination. An alert requires a flagged window with p95 above 650 ms, or two or more 5xx responses. Repeated windows of the same incident are grouped.

Run `python -m lab.intelligence.evaluate` after installing requirements-test.txt. The local deterministic check generated 100 windows per group with a separate seed. Normal windows had 4 ML outliers and zero operational alerts. All 100 windows with three extreme delays and all 100 with three forced failures produced alerts. This controlled sanity check uses simulated conditions with large separation. It cannot establish production accuracy or generalization.

The CSV contains up to one hour of overlapping windows on the current temporary instance. SQLite output is not shared across replicas. Hosted processes can stop when idle. Browser alerts and external notifications are for demonstrations, not round-the-clock paging.

## Optional integrations

Use server-side production environment settings only. Never put keys in Git or client-side HTML.

- Groq takes numeric synthetic window metrics and classification only. The default model is openai/gpt-oss-20b. Each incident type has a 90-second cooldown per instance.
- For a separate free Supabase project run [the schema](integrations/supabase.sql) in SQL Editor. Configure MONITOR_DB_URL with the project origin and MONITOR_DB_KEY with a server-side secret API key. The RPC batches up to 100 rows every 30 seconds, deduplicates by timestamp, and trims records older than seven days on write. Check the monitor_windows table to verify ingestion. The public view uses the local store.
- Use a dedicated Telegram bot for a private recipient who has started the chat. Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID only with permission to deliver notifications. Each instance limits messages to one per five minutes. Anyone triggering a drill can cause a notification.
- Redeploy after editing Vercel variables. Disabled integrations appear as not connected. Free tiers have limits. Do not enable paid billing or auto-recharge.

## CI and deployment

The monitoring workflow tests the feature branch and pull requests on a standard Linux runner. It validates Compose, builds the Vercel image and checks live data in the container. Vercel's Git integration can independently create preview builds. Production was deployed with the CLI. The Actions production job is intentionally restricted to main after checks and is off until ENABLE_VERCEL_CD is true, a VERCEL_TOKEN secret and VERCEL_ORG_ID and VERCEL_PROJECT_ID variables exist. If using the Actions gate disable parallel automatic production builds from Git first.

The original Compose app and viewer remain separate. The additional page runs with Dockerfile.vercel. For a local Linux container run `docker build -f Dockerfile.vercel -t monitoring-lab .` then `docker run --rm -p 127.0.0.1:8080:80 monitoring-lab` and visit http://localhost:8080/incidents.
