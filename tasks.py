import json
import logging
import os
import signal
import sys
import threading

import checks

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("tasks")


def predeploy():
    result = checks.record_deploy()
    logger.info(f"predeploy: {json.dumps(result)}")
    return 0


def job():
    ok, results = checks.run_all()
    logger.info(f"job checks: {json.dumps(results)}")
    return 0 if ok else 1


def worker():
    interval = int(os.getenv("HEARTBEAT_SECONDS", "30"))
    # time.sleep resumes after a signal handler (PEP 475), so SIGTERM would wait
    # out the interval and Porter's grace period could SIGKILL the worker first.
    stopping = threading.Event()

    def stop(signum, _frame):
        logger.info(f"worker received {signal.Signals(signum).name}, exiting")
        stopping.set()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    while not stopping.is_set():
        logger.info(f"worker heartbeat (every {interval}s)")
        stopping.wait(interval)
    return 0


COMMANDS = {"predeploy": predeploy, "job": job, "worker": worker}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in COMMANDS:
        print(f"usage: python tasks.py {{{'|'.join(COMMANDS)}}}", file=sys.stderr)
        sys.exit(2)
    sys.exit(COMMANDS[sys.argv[1]]())
