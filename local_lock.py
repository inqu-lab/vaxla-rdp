"""Automatic locking for the physical X11 viewer only."""
import os
from pathlib import Path
import select
import subprocess

DEFAULT_SECONDS = 300


def idle_seconds():
    """Read the real user's settings before creating the viewer's temporary HOME."""
    config = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    path = Path(config) / "vaxla" / "idle-seconds"
    try:
        seconds = int(path.read_text().strip())
        # XSetScreenSaver uses a signed 16-bit timeout. Zero disables it.
        if 1 <= seconds <= 32767:
            return seconds
    except FileNotFoundError:
        return DEFAULT_SECONDS
    except (OSError, ValueError):
        pass
    raise ValueError(f"Set {path} to a number of seconds between 1 and 32767.")


def watch(env):
    # Set this on the physical X11 server, never on the shared desktop.
    subprocess.run(["xset", "s", str(idle_seconds()), "0"], env=env, check=True, timeout=5)
    subprocess.run(["xset", "s", "reset"], env=env, check=True, timeout=5)
    args = ["xss-lock", "--transfer-sleep-lock"]
    if env.get("XDG_SESSION_ID"):
        args += ["--session", env["XDG_SESSION_ID"]]
    return args + ["--", "/usr/bin/python3", "-I", str(Path(__file__).resolve())]


def notify_viewer():
    # xss-lock passes its logind sleep-delay FD to this process on suspend.
    # Notify only our own launcher, never the current owner of the desktop.
    # Keep the delay FD open until the launcher has reaped the viewer and
    # closed the read end of the pipe, or the timeout expires.
    os.write(1, b"L")
    if "XSS_SLEEP_LOCK_FD" in os.environ:
        poller = select.poll()
        poller.register(1, select.POLLERR | select.POLLHUP)
        poller.poll(5000)


if __name__ == "__main__":
    notify_viewer()
