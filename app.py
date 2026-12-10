import logging
import os
import threading
import time
from datetime import datetime, timezone

from flask import Flask, jsonify, request

import checks

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

MAX_LOAD_SECONDS = 300

app = Flask(__name__)
app.config['JSONIFY_PRETTYPRINT_REGULAR'] = True
app.config['HOST'] = os.getenv('HOST', '0.0.0.0')
app.config['PORT'] = int(os.getenv('PORT', 5000))
app.config['DEBUG'] = os.getenv('DEBUG', 'False').lower() == 'true'


def now():
    return datetime.now(timezone.utc).isoformat()


@app.route('/health', methods=['GET'])
def health():
    return jsonify({'status': 'healthy', 'timestamp': now()}), 200


@app.route('/api/requests', methods=['GET', 'POST'])
def requests():
    if request.method == 'GET':
        return jsonify({
            'method': 'GET',
            'message': 'Request received',
            'timestamp': now(),
            'headers': dict(request.headers)
        }), 200

    try:
        data = request.get_json() if request.is_json else request.form.to_dict()
        return jsonify({
            'method': 'POST',
            'message': 'Request received',
            'timestamp': now(),
            'data': data,
            'headers': dict(request.headers)
        }), 201
    except Exception as e:
        logger.error(f"Error processing POST request: {str(e)}")
        return jsonify({
            'error': 'Failed to process request',
            'message': str(e)
        }), 400


@app.route('/checks', methods=['GET'])
def all_checks():
    ok, results = checks.run_all()
    return jsonify({'ok': ok, 'timestamp': now(), 'checks': results}), 200 if ok else 503


@app.route('/checks/<name>', methods=['GET'])
def one_check(name):
    check = checks.CHECKS.get(name)
    if check is None:
        return jsonify({'error': f'unknown check {name!r}', 'available': list(checks.CHECKS)}), 404
    result = check()
    return jsonify({name: result}), 503 if result['status'] == 'fail' else 200


def burn_cpu(seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        pass
    logger.info(f"CPU load finished after {seconds}s")


@app.route('/load', methods=['POST', 'GET'])
def load():
    seconds = min(request.args.get('seconds', 30, type=int), MAX_LOAD_SECONDS)
    # Runs in a thread so this worker keeps answering /health; a blocked
    # worker fails the liveness probe and Porter restarts the pod mid-test.
    threading.Thread(target=burn_cpu, args=(seconds,), daemon=True).start()
    logger.info(f"CPU load started for {seconds}s")
    return jsonify({'message': 'CPU load started', 'seconds': seconds}), 202


@app.errorhandler(404)
def not_found(error):
    return jsonify({
        'error': 'Not found',
        'message': 'The requested resource was not found'
    }), 404


@app.errorhandler(500)
def internal_error(error):
    logger.error(f"Internal server error: {str(error)}")
    return jsonify({
        'error': 'Internal server error',
        'message': 'An unexpected error occurred'
    }), 500


if __name__ == '__main__':
    logger.info(f"Starting Flask app on {app.config['HOST']}:{app.config['PORT']}")
    app.run(
        host=app.config['HOST'],
        port=app.config['PORT'],
        debug=app.config['DEBUG']
    )
