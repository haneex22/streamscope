"""One-command local PostgreSQL cluster and application."""

import os
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

import uvicorn


def cluster():
    folder = Path(".runtime")
    folder.mkdir(exist_ok=True)
    secret = folder / "password"
    binary = shutil.which("pg_ctl")
    if not binary:
        binary = next(
            Path("C:/Program Files/PostgreSQL").glob("*/bin/pg_ctl.exe"), None
        )
    if not binary:
        raise SystemExit("Install PostgreSQL or set DATABASE_URL")
    data = folder / "pg"
    common = ["-D", str(data)]
    if not (data / "PG_VERSION").exists():
        secret.write_text(secrets.token_hex(24))
        subprocess.run(
            [
                str(Path(binary).with_name("initdb")),
                *common,
                "-U",
                "stream",
                "--auth=scram-sha-256",
                "--pwfile=" + str(secret),
                "--locale=C",
                "-E",
                "UTF8",
            ],
            check=True,
        )
    ctl = [str(binary), *common]
    started = (
        subprocess.run(
            [*ctl, "status"], check=False, stdout=subprocess.DEVNULL
        ).returncode
        != 0
    )
    if started:
        subprocess.run(
            [*ctl, "-l", ".runtime/db.log", "-o", "-p 55438 -h 127.0.0.1", "start"],
            check=True,
        )
    os.environ["DATABASE_URL"] = (
        f"postgresql://stream:{secret.read_text().strip()}@127.0.0.1:55438/postgres"
    )
    return ctl if started else None


if __name__ == "__main__":
    ctl = None if os.getenv("DATABASE_URL") else cluster()
    try:
        if "compare" in sys.argv:
            subprocess.run([sys.executable, "compare.py"], check=True)
        elif "test" in sys.argv:
            subprocess.run([sys.executable, "-m", "pytest", "-q"], check=True)
        else:
            uvicorn.run("server:app", host="127.0.0.1", port=8038)
    finally:
        if ctl:
            subprocess.run([*ctl, "stop"], check=True)
