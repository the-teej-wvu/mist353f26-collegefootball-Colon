"""Start/stop only this app's processes. No changes to Windows script policy."""

import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import urllib.request
import psutil

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / ".local" / "processes.json"


def stop():
    if not STATE.exists():
        print("No saved app session.")
        return
    for item in json.loads(STATE.read_text(encoding="utf-8-sig")):
        try:
            process = psutil.Process(item["id"])
            command = process.cmdline()
            app_command = (
                "uvicorn" in command and "API.main_apis:app" in command
            ) or "node_modules/vite/bin/vite.js" in command
            app_directory = Path(process.cwd()).resolve() in (
                ROOT.resolve(),
                (ROOT / "UI").resolve(),
            )
            if (
                abs(process.create_time() - item["created"]) < 0.01
                and app_command
                and app_directory
            ):
                descendants = process.children(recursive=True)
                targets = list(reversed(descendants)) + [process]
                for target in targets:
                    try:
                        target.terminate()
                    except psutil.NoSuchProcess:
                        pass
                for target in targets:
                    try:
                        target.wait(timeout=5)
                    except psutil.NoSuchProcess:
                        pass
                    except psutil.TimeoutExpired:
                        target.kill()
        except psutil.NoSuchProcess:
            pass
    STATE.unlink()
    print("App stopped.")


def available(port):
    with socket.socket() as probe:
        probe.settimeout(0.5)
        if probe.connect_ex(("127.0.0.1", port)) == 0:
            raise RuntimeError(
                f"Port {port} is already in use. Stop that service first."
            )


def start(demo, production):
    if STATE.exists():
        raise RuntimeError(
            "A saved app session exists. Run Stop.cmd before starting again."
        )
    available(8000)
    if not production:
        available(5173)
    if demo:
        os.environ["DB_BACKEND"] = "sqlite"
    sys.path.insert(0, str(ROOT))
    from Data.database import migrate

    migrate()
    STATE.parent.mkdir(exist_ok=True)
    processes = []
    flags = (
        {
            "creationflags": subprocess.CREATE_NO_WINDOW
            | subprocess.CREATE_NEW_PROCESS_GROUP
        }
        if os.name == "nt"
        else {"start_new_session": True}
    )

    def launch(args, cwd, label):
        with (
            (STATE.parent / f"{label}.log").open("w", encoding="utf-8") as out,
            (STATE.parent / f"{label}-errors.log").open("w", encoding="utf-8") as err,
        ):
            process = subprocess.Popen(
                args, cwd=cwd, stdout=out, stderr=err, env=os.environ.copy(), **flags
            )
        processes.append(process)
        return process

    try:
        api = launch(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "API.main_apis:app",
                "--host",
                "127.0.0.1",
                "--port",
                "8000",
                "--no-access-log",
            ],
            ROOT,
            "api",
        )
        for _ in range(45):
            if api.poll() is not None:
                raise RuntimeError("API exited. Check .local/api-errors.log.")
            try:
                with urllib.request.urlopen(
                    "http://127.0.0.1:8000/health", timeout=2
                ) as response:
                    health = json.load(response)
                if health["status"] == "ok":
                    break
            except (OSError, ValueError):
                time.sleep(0.3)
        else:
            raise RuntimeError("API did not become ready.")
        if not production:
            nodes = list((ROOT / ".tools").glob("node-*-win-x64/node.exe"))
            node = str(nodes[0]) if nodes else "node"
            ui = launch(
                [
                    node,
                    "node_modules/vite/bin/vite.js",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    "5173",
                    "--strictPort",
                ],
                ROOT / "UI",
                "ui",
            )
            for _ in range(30):
                if ui.poll() is not None:
                    raise RuntimeError("Frontend exited. Check .local/ui-errors.log.")
                try:
                    with urllib.request.urlopen(
                        "http://127.0.0.1:5173", timeout=2
                    ) as response:
                        if response.status == 200:
                            break
                except OSError:
                    time.sleep(0.3)
            else:
                raise RuntimeError("Frontend did not become ready.")
        state = []
        for process in processes:
            parent = psutil.Process(process.pid)
            for target in list(reversed(parent.children(recursive=True))) + [parent]:
                cmd = target.cmdline()
                if "API.main_apis:app" in cmd or "node_modules/vite/bin/vite.js" in cmd:
                    state.append({"id": target.pid, "created": target.create_time()})
        STATE.write_text(json.dumps(state), encoding="utf-8")
        print("App: http://localhost:" + ("8000" if production else "5173"))
        print("API docs: http://localhost:8000/docs | Database: " + health["database"])
        print("Stop with Stop.cmd")
    except BaseException:
        for process in processes:
            if process.poll() is None:
                for child in psutil.Process(process.pid).children(recursive=True):
                    try:
                        child.terminate()
                    except psutil.NoSuchProcess:
                        pass
                process.terminate()
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--production", action="store_true")
    parser.add_argument("--stop", action="store_true")
    args = parser.parse_args()
    try:
        stop() if args.stop else start(args.demo, args.production)
    except Exception as exc:
        # Connection exceptions can contain configuration; only show known launcher messages.
        print(
            str(exc)
            if isinstance(exc, RuntimeError)
            else "Startup failed. Verify .env, dependencies, and Azure SQL connectivity.",
            file=sys.stderr,
        )
        raise SystemExit(1)
