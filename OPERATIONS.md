# Monitoring demo operations

The [live viewer](https://cloud-monitoring-sim.vercel.app/) and [incident lab](https://cloud-monitoring-sim.vercel.app/incidents) run on Vercel. Allow a minute for startup. Traffic is synthetic. Opening the public simulator and injecting a fault can deliver a Telegram message to the configured recipient.

## Hourly ETL

Install requirements-test.txt. Run `python analysis/hourly.py --csv windows.csv` using the incident page's downloaded CSV, or run `python analysis/hourly.py` with MONITOR_DB_URL and MONITOR_DB_KEY in the local process environment for the dedicated monitoring database. Keep the secret server-side. The database mode reads up to seven days in timestamp order using pages of 500. It makes no writes to Supabase.

Pandas normalizes timestamps to UTC, validates numeric fields and deduplicates windows. SQLite replaces the local hourly snapshot inside a transaction. The outputs are monitor-hourly.db and hourly.csv. This is an on-demand job. The newest hour can be incomplete. A window spans 12 requests and overlaps its neighbours. Four latency windows might represent just one incident. Mean window error percentage is an unweighted average, and peak p95 is the largest window p95.

## Automated deployment test

On the incident branch, GitHub Actions tests the Python code and Compose configuration, checks Terraform and Kubernetes schemas, and builds Dockerfile.vercel. After a container smoke test, it loads the image into a disposable kind cluster, applies the Deployment and ClusterIP Service, checks rollout and probes the scoring API via port forwarding. The runner and cluster are temporary. This uses no production secrets. After successful checks a source zip is available for one day. The separate Vercel production job remains gated on main and disabled by default.

## EC2 design only

CI runs terraform fmt, init and validate under infra/ec2 without AWS credentials. The example assumes a default VPC and public subnet in Mumbai. It restricts inbound HTTP to one viewer /32 and builds the pinned public simulator revision without production secrets. It is a demo template with no TLS or persistent database. Terraform validation does not test bootstrapping or verify cloud availability. Provisioning a VM, storage or public IP can incur charges. No apply step is part of this workflow.
