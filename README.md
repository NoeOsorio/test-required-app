# test-required-app

A small Flask app for testing Porter features end to end. It has no `Dockerfile`
on purpose, so every deploy exercises Porter's buildpack build
(`heroku/builder` + `heroku/python`, Python version from `.python-version`).

Each Porter feature is switched on by an environment variable. A check whose
variable is not set reports `skip`, so the same app works for a bare deploy and
for one with every addon attached.

## Processes (`Procfile`)

| Process | Command | Porter service type |
|---|---|---|
| `web` | `gunicorn app:app --bind 0.0.0.0:${PORT:-5000}` | Web service, port `5000` |
| `worker` | `python tasks.py worker` | Worker: logs a heartbeat every `HEARTBEAT_SECONDS` (default 30) and exits cleanly on `SIGTERM` |
| `job` | `python tasks.py job` | Job or cron job: runs every check, exits `1` if any fails |
| `release` | `python tasks.py predeploy` | Pre-deploy: records the deploy in Postgres |

For private networking, add a second web service with the same command as `web`
and no public domain, then point `PRIVATE_SERVICE_URL` at its internal URL.

## Checks

`GET /checks` runs every check and returns `200` when none fails, `503`
otherwise. `GET /checks/<name>` runs one.

| Check | Enabled by | Passes when |
|---|---|---|
| `postgres` | `DB_URL` | It can connect, write and read back a row |
| `predeploy` | `DB_URL` | The `porter_deploys` table has rows written by the pre-deploy job; `runs` counts deploys |
| `redis` | `REDIS_URL` | It can `SET` and `GET` a key |
| `private-network` | `PRIVATE_SERVICE_URL` | `GET <url>/health` answers from inside the cluster |
| `env` | `REQUIRED_ENV_VARS` (comma-separated names) | Every listed variable exists; only names are reported, never values |

`DB_URL` and `REDIS_URL` are the names Porter puts in the environment group of a
Postgres or Redis datastore, so attaching that group to the app enables the
check.

## Other endpoints

- `GET /health`: liveness and readiness probe target.
- `GET|POST /api/requests`: echoes the method, headers and (for `POST`) the body,
  to inspect what reaches the app through the load balancer.
- `POST /load?seconds=N`: burns one CPU core for `N` seconds (max 300) in the
  background, to trigger autoscaling.

## Running locally

```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
gunicorn app:app --bind 0.0.0.0:5000
curl localhost:5000/checks
```

<!-- RUN-8792 repro: postgres only in test-required-app template -->
