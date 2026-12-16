"""Run all three local checks and return a failing exit code if any fails."""
from pathlib import Path
from shutil import which
import subprocess
import sys

APP = Path(__file__).resolve().parents[2]


def main():
    backend = APP / "backend"
    scripts = backend / ".venv" / ("Scripts" if sys.platform == "win32" else "bin")
    checks = [
        (backend, [str(scripts / "python"), "-m", "bandit", "-q", "-r", "apps", "common",
                   "config", "-x", "tests,migrations", "-ll"]),
        (backend, [sys.executable, "-m", "pip_audit", "-r", "requirements.txt",
                   "--progress-spinner", "off"]),
        (APP / "frontend", [which("npm.cmd" if sys.platform == "win32" else "npm") or "npm", "audit"]),
    ]
    failed = False
    for cwd, command in checks:
        print("Running", *command, flush=True)
        result = subprocess.run(command, cwd=cwd, check=False)
        failed |= result.returncode != 0
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
