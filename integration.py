#!/usr/bin/python3
"""Exercise real Xfce and two isolated X11 seats without touching a login."""
import argparse
from contextlib import ExitStack
import os
from pathlib import Path
import secrets
import signal
import socket
import struct
import subprocess as sp
import sys
import tempfile
import time

import vaxlad


def wait_for(check, seconds=12):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            if check():
                return
        except sp.CalledProcessError:
            pass  # xwininfo races with windows being mapped during startup.
        time.sleep(0.1)
    raise RuntimeError(f"Timeout: {check.__doc__ or check}")


def stop(p):
    if p.poll() is None:
        p.terminate()
        try:
            p.wait(timeout=5)
        except sp.TimeoutExpired:
            p.kill()
            p.wait()


def two_monitors(path, ready):
    """Create two RandR outputs on the private test display via RFB 3.8."""
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(4)
        s.connect(str(path))

        def read(n):
            data = b""
            while len(data) < n:
                part = s.recv(n - len(data))
                if not part:
                    raise EOFError("Test display closed during monitor setup")
                data += part
            return data

        s.sendall(read(12))  # RFB version
        methods = read(read(1)[0])
        assert 1 in methods
        s.sendall(b"\x01")  # None, on the test process's private Unix socket
        result = read(4)
        assert result == bytes(4)
        s.sendall(b"\x01")  # ClientInit
        read(int.from_bytes(read(24)[-4:], "big"))  # ServerInit and name
        s.sendall(struct.pack(">BBHi", 2, 0, 1, -308))  # ExtendedDesktopSize
        s.sendall(struct.pack(">BBHHBB", 251, 0, 1920, 720, 2, 0) + b"".join(
            struct.pack(">IHHHHI", i, i * 960, 0, 960, 720, 0) for i in [0, 1]))
        wait_for(ready)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dual", action="store_true", help="Use two local monitors and one remote monitor")
    parser.add_argument("--lock", action="store_true", help="Exercise idle locking and a simulated suspend")
    parser.add_argument("--quality", action="store_true", help="Compare rendered pixels on both sides of the viewer")
    args = parser.parse_args()
    dual = args.dual
    if not os.getuid():
        sys.exit("Run the test as a normal user.")
    os.umask(0o077)
    with tempfile.TemporaryDirectory() as tmp, ExitStack() as tasks:
        base = Path(tmp)
        directory = base / "vaxla"
        directory.mkdir()
        env = {k: os.environ[k] for k in ("PATH", "LD_LIBRARY_PATH", "XDG_DATA_DIRS") if k in os.environ}
        env.update(HOME=tmp, XDG_RUNTIME_DIR=tmp, LANG="C.UTF-8",
                   DBUS_SYSTEM_BUS_ADDRESS=f"unix:path={base}/no-system-bus")

        def start(args, **extra):
            p = sp.Popen(args, env=dict(env, **extra), stdin=sp.DEVNULL)
            tasks.callback(stop, p)
            return p

        def command(display, *args, auth=None):
            return sp.check_output(args, env=dict(env, DISPLAY=display,
                                   XAUTHORITY=str(auth or base / "outer")), text=True)

        def outer(size, split=False):
            display = f":{11000 + secrets.randbelow(4000)}"
            sp.run(["xauth", "-f", base / "outer"], text=True, check=True,
                   input=f"add {display} . {secrets.token_hex(16)}\n")
            options = ["-noreset", "-nolisten", "tcp", "-auth", base / "outer"]
            if split:
                path = base / "outer.sock"
                p = start(["Xtigervnc", display, "-geometry", size, "-rfbport", "-1",
                           "-rfbunixpath", path, "-SecurityTypes", "None", *options])
                wait_for(path.is_socket)
                two_monitors(path, lambda: "Monitors: 2" in command(display, "xrandr", "--listmonitors"))
            else:
                p = start(["Xvfb", display, "-screen", "0", size + "x24", *options])
            wait_for(lambda: p.poll() is None and Path(f"/tmp/.X11-unix/X{display[1:]}").is_socket())
            return display

        seat_env = {}
        if args.lock:
            # Give xss-lock an isolated login manager, never use the host system bus.
            bus = sp.Popen(["dbus-daemon", "--session", "--nofork", "--print-address=1"],
                           env=env, stdout=sp.PIPE, text=True)
            tasks.callback(bus.stdout.close)
            tasks.callback(stop, bus)
            address = bus.stdout.readline().strip()
            assert address
            login = start(["/usr/bin/python3", Path(__file__).with_name("simulate_logind.py"), base],
                          DBUS_SESSION_BUS_ADDRESS=address)
            wait_for((base / "test-ready").exists)
            seat_env.update(DBUS_SYSTEM_BUS_ADDRESS=address, XDG_SESSION_ID="test")
            inhibited = base / "inhibited"

        def attach(mode, display):
            return start([sys.executable, "-c",
                          "import sys,viewer,pathlib; sys.exit(viewer.run(pathlib.Path(sys.argv[1]),sys.argv[2]))",
                          directory, mode], DISPLAY=display, XAUTHORITY=str(base / "outer"), **seat_env)

        def call(action):
            with socket.socket(socket.AF_UNIX) as s:
                s.settimeout(8)
                s.connect(str(directory / "control"))
                s.sendall(action.encode() + b"\n")
                return vaxlad.request(s).decode().strip()

        local_size = "1920x720" if dual else "1280x800"
        local, remote = outer(local_size, dual), outer("1024x768")
        daemon = start([sys.executable, "-c",
                        "import vaxlad,pathlib,sys; vaxlad.serve(pathlib.Path(sys.argv[1]))",
                        directory])

        def children_of_daemon():
            return sp.run(["pgrep", "-P", str(daemon.pid)], stdout=sp.PIPE, text=True).stdout.split()

        def cleanup_desktop():
            if daemon.poll() is None:
                for pid in children_of_daemon():
                    try:
                        os.killpg(int(pid), signal.SIGTERM)
                    except ProcessLookupError:
                        pass
                daemon.wait(timeout=10)
        tasks.callback(cleanup_desktop)
        first = attach("local", local)

        def ready():
            """Xfce did not start"""
            assert daemon.poll() is None and first.poll() is None
            try:
                return call("status").endswith(" local")
            except (FileNotFoundError, ConnectionRefusedError):
                return False

        wait_for(ready)
        display = call("status").split()[0]
        auth = directory / "Xauthority"

        def inside(*args):
            return command(display, *args, auth=auth)

        def shown(outer_display, size):
            """Viewer did not display the desktop at the requested size"""
            if dual:
                outputs = inside("xrandr", "--listmonitors")
                count = 2 if outer_display == local else 1
                if f"Monitors: {count}" not in outputs:
                    return False
                if count == 2 and ("+960+0" not in outputs or outputs.count("960/") != 2):
                    return False
            return ("VNC" in command(outer_display, "xwininfo", "-root", "-tree")
                    and size in inside("xdpyinfo"))

        def compare_pixels(outer_display):
            if args.quality:
                probe = start(["/usr/bin/python3", Path(__file__).with_name("check_pixels.py"),
                               outer_display, base / "outer"], DISPLAY=display, XAUTHORITY=str(auth))
                assert probe.wait(timeout=10) == 0

        wait_for(lambda: shown(local, local_size))
        wait_for(lambda: "xfwm4" in inside("xwininfo", "-root", "-tree").lower())
        # Neither the outer session's cookie nor a TCP port should give
        # access to the private desktop.
        assert sp.run(["xdpyinfo"], env=dict(env, DISPLAY=display, XAUTHORITY=str(base / "outer")),
                      stdout=sp.DEVNULL, stderr=sp.DEVNULL).returncode != 0
        children = children_of_daemon()
        server, = [pid for pid in children if Path(f"/proc/{pid}/comm").read_text().strip() == "Xtigervnc"]
        fds = {os.readlink(fd) for fd in Path(f"/proc/{server}/fd").iterdir()}
        for name in ("tcp", "tcp6"):
            for row in Path(f"/proc/net/{name}").read_text().splitlines()[1:]:
                assert "socket:[" + row.split()[9] + "]" not in fds

        sample = start(["xmessage", "-center", "-title", "VaxlaProbe", "-default", "okay",
                        "Vaxla 2.0"], DISPLAY=display, XAUTHORITY=str(auth))
        wait_for(lambda: "VaxlaProbe" in inside("xwininfo", "-root", "-tree"))
        compare_pixels(local)
        for old, new, mode, size in [(local, remote, "remote", "1024x768"),
                                      (remote, local, "local", local_size)]:
            second = attach(mode, new)
            assert first.wait(timeout=10) == 0
            assert "VNC" not in command(old, "xwininfo", "-root", "-tree")
            wait_for(lambda: shown(new, size))
            compare_pixels(new)
            assert call("status") == f"{display} {mode}"
            assert sample.poll() is None and "VaxlaProbe" in inside("xwininfo", "-root", "-tree")
            print("OK", mode, size, display, "same window", sample.pid, flush=True)
            first = second

        # Keep the application alive with no viewer, then open a fresh one.
        assert call("disconnect") == "OK"
        assert first.wait(timeout=5) == 0
        assert call("status") == f"{display} idle"
        assert sample.poll() is None
        first = attach("local", local)
        wait_for(lambda: shown(local, local_size))
        assert call("status") == f"{display} local"

        if args.lock:
            wait_for(inhibited.exists)
            login.send_signal(signal.SIGUSR1)
            assert first.wait(timeout=5) == 0
            wait_for(lambda: not inhibited.exists())
            assert call("status") == f"{display} idle"
            assert "VNC" not in command(local, "xwininfo", "-root", "-tree")
            print("OK simulated suspend, local viewer closed, sleep inhibitor released", flush=True)

            settings = base / ".config/vaxla/idle-seconds"
            settings.parent.mkdir(exist_ok=True, parents=True)
            settings.write_text("3\n")
            first = attach("local", local)
            wait_for(lambda: shown(local, local_size))
            wait_for(inhibited.exists)
            command(local, "xdotool", "mousemove", "90", "90")
            time.sleep(1.7)
            command(local, "xdotool", "mousemove", "180", "180")
            time.sleep(1.7)
            assert first.poll() is None
            assert first.wait(timeout=5) == 0
            assert "VNC" not in command(local, "xwininfo", "-root", "-tree")
            assert call("status") == f"{display} idle"
            assert sample.poll() is None
            wait_for(lambda: not inhibited.exists())
            print("OK physical input reset the idle clock, then local auto-lock", flush=True)

            first = attach("remote", remote)
            wait_for(lambda: shown(remote, "1024x768"))
            login.send_signal(signal.SIGUSR1)
            time.sleep(3.5)
            assert first.poll() is None and not inhibited.exists()
            assert call("status") == f"{display} remote"
            settings.unlink()
            back = attach("local", local)
            assert first.wait(timeout=5) == 0
            first = back
            wait_for(lambda: shown(local, local_size))
            assert sample.poll() is None
            print("OK remote viewer unaffected, same application after local login", flush=True)

        # A display change may focus another window. Activate the probe first,
        # then send Return only to the physical side of the viewer.
        inside("xdotool", "search", "--name", "^VaxlaProbe$", "windowactivate")
        wait_for(lambda: "VaxlaProbe" in inside("xdotool", "getactivewindow", "getwindowname"))
        command(local, "xdotool", "key", "Return")
        assert sample.wait(timeout=5) == 0
        print("OK input, disconnect, reattach, Xauthority, no TCP", flush=True)
        # Simulate the end of xfce4-session; the service should clean up X.
        session, = [pid for pid in children if pid != server]
        os.killpg(int(session), signal.SIGTERM)
        assert daemon.wait(timeout=10) == 0
        assert first.wait(timeout=5) == 0
        assert not any(directory.iterdir())


if __name__ == "__main__":
    main()
