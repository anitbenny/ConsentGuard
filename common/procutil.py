import os
import signal
import subprocess


def spawn(args, env, log_path, cwd):
    log_path.parent.mkdir(parents=True, exist_ok=True)
    options = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True}
    with log_path.open("ab") as log:
        return subprocess.Popen(args, env=env, cwd=cwd, stdout=log, stderr=subprocess.STDOUT, **options)


def kill_tree(process):
    if process is None or process.poll() is not None:
        return
    if os.name == "nt":
        result = subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True, timeout=15)
        if result.returncode and process.poll() is None:
            raise RuntimeError(f"taskkill could not stop owned child {process.pid}: {result.stderr.decode(errors='replace')}")
    else:
        try:
            os.killpg(os.getpgid(process.pid), signal.SIGKILL)
        except ProcessLookupError:
            pass
    process.wait(timeout=10)
