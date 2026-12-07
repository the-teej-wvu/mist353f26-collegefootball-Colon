"""Portable dependency bootstrap launched by uv from Setup.cmd."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def run(*args, cwd=ROOT, env=None):
    subprocess.run(list(map(str, args)), cwd=cwd, env=env, check=True)


if __name__ == "__main__":
    os.environ["UV_PYTHON_INSTALL_DIR"] = str(ROOT / ".tools" / "python")
    os.environ["UV_CACHE_DIR"] = str(ROOT / ".tools" / "uv-cache")
    if not (ROOT / ".env").exists():
        shutil.copyfile(ROOT / ".env.example", ROOT / ".env")
    uv = shutil.which("uv")
    python = ROOT / ".venv" / "Scripts" / "python.exe"
    if not python.exists():
        run(uv, "venv", "--python", "3.12", "--managed-python", ROOT / ".venv")
    run(uv, "pip", "install", "--python", python, "-r", ROOT / "requirements-dev.txt")
    nodes = list((ROOT / ".tools").glob("node-*-win-x64/node.exe"))
    if not nodes:
        with urllib.request.urlopen("https://nodejs.org/dist/index.json") as response:
            release = next(
                r
                for r in json.load(response)
                if r["version"].startswith("v24.") and r["lts"]
            )
        archive = f"node-{release['version']}-win-x64.zip"
        url = f"https://nodejs.org/dist/{release['version']}/"
        with urllib.request.urlopen(url + "SHASUMS256.txt") as response:
            expected = next(
                line.split()[0]
                for line in response.read().decode().splitlines()
                if line.endswith(" " + archive)
            )
        archive_path = ROOT / ".tools" / archive
        urllib.request.urlretrieve(url + archive, archive_path)
        if hashlib.sha256(archive_path.read_bytes()).hexdigest() != expected:
            raise RuntimeError("Node checksum mismatch")
        with zipfile.ZipFile(archive_path) as bundle:
            for entry in bundle.namelist():
                target = (ROOT / ".tools" / entry).resolve()
                if not target.is_relative_to((ROOT / ".tools").resolve()):
                    raise RuntimeError("Unsafe archive path")
            bundle.extractall(ROOT / ".tools")
        nodes = list((ROOT / ".tools").glob("node-*-win-x64/node.exe"))
    node = nodes[0]
    npm = node.parent / "node_modules" / "npm" / "bin" / "npm-cli.js"
    env = {**os.environ, "PATH": str(node.parent) + os.pathsep + os.environ["PATH"]}
    run(
        node,
        npm,
        "ci" if (ROOT / "UI" / "package-lock.json").exists() else "install",
        "--no-audit",
        "--no-fund",
        cwd=ROOT / "UI",
        env=env,
    )
    run(node, npm, "run", "build", cwd=ROOT / "UI", env=env)
    run(python, "-m", "Data.database")
    print("Setup complete. Run Start.cmd.")
