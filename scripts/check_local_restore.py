"""Exercise PostgreSQL dump/restore and file recovery in a disposable local cluster.

Use a non-root account with PostgreSQL server/client tools on PATH. No staging
or production state is read. Synthetic files stand in for deployment artifacts.
"""
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time

BACKEND = Path(__file__).resolve().parents[1] / "backend"


def file_hashes(root):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in root.iterdir()}


def main():
    with tempfile.TemporaryDirectory(prefix="adbot-restore-") as temp:
        root = Path(temp)
        cluster = root / "pg"
        env = {k: v for k, v in os.environ.items() if not k.startswith(("PG", "ADBOT_"))}
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = str(sock.getsockname()[1])
        password = secrets.token_hex(24)
        pwfile = root / "init"
        pwfile.write_text(password + "\n")
        env.update(PGHOST="127.0.0.1", PGUSER="drill", PGPORT=port, PGPASSWORD=password, ADBOT_ENVIRONMENT="development",
                   ADBOT_API_KEYS="disposable-test-only-00000000000000", ADBOT_ARTIFACT_DIR=str(root / "artifacts"))

        def run(*args):
            return subprocess.run(args, cwd=BACKEND, env=env, check=True, timeout=90, text=True,
                                  stdout=subprocess.PIPE).stdout

        def migrate(db, *args):
            env["ADBOT_DATABASE_URL"] = f"postgresql+psycopg:///{db}"
            run(sys.executable, "-m", "alembic", *args)

        def rows(db):
            return run("psql", "-X", "-v", "ON_ERROR_STOP=1", "-d", db, "-Atc",
                       "SELECT row_to_json(w) FROM websites w ORDER BY id; SELECT version_num FROM alembic_version;")

        run("initdb", "-D", cluster, "-U", "drill", "-A", "scram-sha-256", f"--pwfile={pwfile}",
            "--no-locale", "--encoding=UTF8")
        try:
            run("pg_ctl", "-D", cluster, "-l", root / "server.log", "-o", f"-h 127.0.0.1 -p {port} -c unix_socket_directories=''", "-w", "start")
        except subprocess.CalledProcessError:
            print((root / "server.log").read_text(), file=sys.stderr)
            raise
        try:
            run("createdb", "original")
            run("createdb", "restored")
            migrate("original", "upgrade", "head")
            migrate("original", "check")
            run("psql", "-X", "-v", "ON_ERROR_STOP=1", "-d", "original", "-c", """
                INSERT INTO websites (id, owner, name, base_url, allowed_domains, configuration, created_at, updated_at)
                SELECT i::text, 'fixture', 'Example '||i, 'https://example.org/', '["example.org"]',
                       json_build_object('max_pages',i), 1, 1 FROM generate_series(1,20) AS i
            """)
            original, restored = root / "original", root / "restored"
            original.mkdir()
            (original / "artifact.csv").write_text("id,value\n1,reference\n")
            (original / "config.json").write_text(json.dumps({"fixture": True}))
            run("pg_dump", "-Fc", "-f", root / "original.dump", "original")
            archive = shutil.make_archive(str(root / "backup"), "zip", original)
            started = time.monotonic()
            run("pg_restore", "--exit-on-error", "-d", "restored", root / "original.dump")
            shutil.unpack_archive(archive, restored)
            elapsed = time.monotonic() - started
            reference = rows("original")
            if rows("restored") != reference or len(reference.splitlines()) != 21:
                raise RuntimeError("Database content or schema revision differs")
            if file_hashes(original) != file_hashes(restored):
                raise RuntimeError("Restored files differ")
            migrate("restored", "check")
            print(json.dumps({"scope": "disposable local fixture", "revision": reference.splitlines()[-1],
                              "website_rows": 20, "matched_files": 2, "restore_seconds": round(elapsed, 3)}))
        finally:
            run("pg_ctl", "-D", cluster, "-m", "fast", "-w", "stop")


if __name__ == "__main__":
    main()
