"""Check that a real job crosses Redis and returns a PostgreSQL-backed result."""
import subprocess


def test_embedding_worker_round_trip():
    code = """
from uuid import uuid4
from apps.catalog.tasks import embed_product_features
pid = 'test-missing-' + uuid4().hex
job = embed_product_features.delay(pid)
try:
    result = job.get(timeout=30)
    assert result['product_id'] == pid and result['missing'] == 1
finally:
    job.forget()
"""
    subprocess.run(
        ["docker", "compose", "exec", "-T", "backend", "python", "manage.py", "shell"],
        input=code, text=True, check=True, timeout=60,
    )
