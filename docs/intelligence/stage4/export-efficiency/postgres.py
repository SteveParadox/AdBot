"""Run only the export page controls, using a disposable local PostgreSQL."""
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import time

from sqlalchemy.engine import URL

IMAGE = "pgvector/pgvector:pg17"
ENV = {key: os.environ[key] for key in ("PATH", "HOME", "LANG", "TMPDIR") if key in os.environ}


def docker(*args, **env):
    return subprocess.run(
        ["docker", "--host=unix:///var/run/docker.sock", *args],
        capture_output=True, timeout=150, check=True, text=True, env={**ENV, **env},
    ).stdout.strip()


def run():
    if not Path("tests/test_export_pages.py").is_file():
        raise SystemExit("Run in backend/")
    password = secrets.token_urlsafe(32)
    print("Local image", docker("image", "inspect", "-f", "{{.Id}}", IMAGE), flush=True)
    cid = docker("run", "--rm", "--pull=never", "-d", "--publish", "127.0.0.1::5432",
                 "--tmpfs", "/var/lib/postgresql/data:rw,size=192m", "-e", "POSTGRES_PASSWORD",
                 IMAGE, "-c", "fsync=off", "-c", "shared_buffers=16MB", POSTGRES_PASSWORD=password)
    try:
        host, port = docker("port", cid, "5432/tcp").split(":")
        if host != "127.0.0.1" or not port.isdigit():
            raise RuntimeError("Loopback required")
        for _ in range(90):
            try:
                if "accepting connections" in docker("exec", cid, "pg_isready", "-h", host, "-U", "postgres"):
                    break
            except subprocess.CalledProcessError:
                pass
            time.sleep(.5)
        else:
            raise RuntimeError("Local test database startup failed")
        print(docker("exec", cid, "postgres", "--version"), flush=True)
        url = URL.create("postgresql+psycopg", "postgres", password, host, int(port), "postgres")
        report = subprocess.run(
            [sys.executable, "-B", "-m", "pytest", "-q", "--tb=no", "-m", "not browser", "tests/test_export_pages.py"],
            capture_output=True, timeout=360, text=True,
            env={**ENV, "ADBOT_TEST_DATABASE_URL": url.render_as_string(hide_password=False),
                 "ADBOT_ALLOWED_HOSTS": "localhost,127.0.0.1,testserver"},
        )
        # Only the summary and failing case names may leave the subprocess.
        for line in report.stdout.splitlines():
            if re.fullmatch(r"[\d ,a-z.]+ in \d+[.]\d+s(?: \([\d:]+\))?", line):
                print(line)
            elif re.match(r"(?:FAILED|ERROR) tests/test_export_pages.py::", line):
                print(*line.split()[:2])
        return report.returncode
    finally:
        docker("stop", "-t", "3", cid)
        print("Stopped disposable database")


if __name__ == "__main__":
    sys.exit(run())
