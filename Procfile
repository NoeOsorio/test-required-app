web: gunicorn app:app --bind 0.0.0.0:${PORT:-5000}
worker: python tasks.py worker
job: python tasks.py job
release: python tasks.py predeploy
