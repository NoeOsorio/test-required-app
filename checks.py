import os
import urllib.request
from datetime import datetime, timezone

import psycopg
import redis

TIMEOUT_SECONDS = 5
DEPLOYS_TABLE = "porter_deploys"


def _now():
    return datetime.now(timezone.utc).isoformat()


def _result(status, **detail):
    return {"status": status, **detail}


def _skip(missing_var):
    return _result("skip", reason=f"{missing_var} is not set")


def check_postgres():
    url = os.getenv("DB_URL")
    if not url:
        return _skip("DB_URL")
    try:
        with psycopg.connect(url, connect_timeout=TIMEOUT_SECONDS) as conn:
            conn.execute("CREATE TEMP TABLE porter_check (value text)")
            conn.execute("INSERT INTO porter_check VALUES (%s)", (_now(),))
            written = conn.execute("SELECT value FROM porter_check").fetchone()[0]
        return _result("pass", written=written)
    except Exception as e:
        return _result("fail", error=str(e))


def check_predeploy():
    url = os.getenv("DB_URL")
    if not url:
        return _skip("DB_URL")
    try:
        with psycopg.connect(url, connect_timeout=TIMEOUT_SECONDS) as conn:
            runs, last_run = conn.execute(
                f"SELECT count(*), max(deployed_at) FROM {DEPLOYS_TABLE}"
            ).fetchone()
        return _result("pass", runs=runs, last_run=last_run.isoformat())
    except psycopg.errors.UndefinedTable:
        return _result("fail", error=f"{DEPLOYS_TABLE} does not exist: predeploy never ran")
    except Exception as e:
        return _result("fail", error=str(e))


def check_redis():
    url = os.getenv("REDIS_URL")
    if not url:
        return _skip("REDIS_URL")
    try:
        client = redis.Redis.from_url(
            url,
            socket_timeout=TIMEOUT_SECONDS,
            socket_connect_timeout=TIMEOUT_SECONDS,
            decode_responses=True,
        )
        written = _now()
        client.set("porter-check", written, ex=60)
        read = client.get("porter-check")
        if read != written:
            return _result("fail", error=f"wrote {written!r}, read {read!r}")
        return _result("pass", written=written)
    except Exception as e:
        return _result("fail", error=str(e))


def check_private_network():
    url = os.getenv("PRIVATE_SERVICE_URL")
    if not url:
        return _skip("PRIVATE_SERVICE_URL")
    target = url.rstrip("/") + "/health"
    try:
        with urllib.request.urlopen(target, timeout=TIMEOUT_SECONDS) as response:
            return _result("pass", target=target, http_status=response.status)
    except Exception as e:
        return _result("fail", target=target, error=str(e))


def check_env():
    names = [n.strip() for n in os.getenv("REQUIRED_ENV_VARS", "").split(",") if n.strip()]
    if not names:
        return _skip("REQUIRED_ENV_VARS")
    missing = [n for n in names if n not in os.environ]
    present = [n for n in names if n in os.environ]
    return _result("fail" if missing else "pass", present=present, missing=missing)


CHECKS = {
    "postgres": check_postgres,
    "predeploy": check_predeploy,
    "redis": check_redis,
    "private-network": check_private_network,
    "env": check_env,
}


def run_all():
    results = {name: check() for name, check in CHECKS.items()}
    ok = all(r["status"] != "fail" for r in results.values())
    return ok, results


def record_deploy():
    url = os.getenv("DB_URL")
    if not url:
        return _skip("DB_URL")
    with psycopg.connect(url, connect_timeout=TIMEOUT_SECONDS) as conn:
        conn.execute(
            f"CREATE TABLE IF NOT EXISTS {DEPLOYS_TABLE} "
            "(id serial PRIMARY KEY, deployed_at timestamptz NOT NULL DEFAULT now())"
        )
        conn.execute(f"INSERT INTO {DEPLOYS_TABLE} DEFAULT VALUES")
    return _result("pass")
