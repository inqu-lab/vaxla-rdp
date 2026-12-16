"""Växla X11 viewer for LightDM and xrdp-sesman."""
import ctypes
from contextlib import contextmanager, ExitStack
import os
from pathlib import Path
import select
import shutil
import signal
import socket
import subprocess
import tempfile
import time

import local_lock


def _acquire(control, path, mode):
    # A Type=exec user service may still be starting its virtual display.
    deadline = time.monotonic() + 10
    control.settimeout(10)
    while True:
        try:
            control.connect(str(path))
            break
        except (FileNotFoundError, ConnectionRefusedError):
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.1)

    control.sendall((mode + "\n").encode("ascii"))
    for byte in (b"O", b"K", b"\n"):
        if control.recv(1) != byte:
            raise ConnectionError("Växla could not take over the desktop.")


def _command(path):
    # TigerVNC treats a regular file as a connection profile, not a socket.
    if not path.is_absolute() or not path.is_socket():
        raise OSError("The private desktop socket is missing.")
    return [
        "xtigervncviewer", "-SecurityTypes=None", "-Shared=0",
        # Both viewers run on the host. Keep RGB lossless over the Unix
        # socket and leave any network compression to the RDP connection.
        "-AutoSelect=0", "-FullColor=1", "-PreferredEncoding=Tight",
        "-NoJPEG=1", "-CustomCompressLevel=1", "-CompressLevel=0",
        "-FullScreen=1", "-FullScreenMode=All", "-FullscreenSystemKeys=1",
        "-RemoteResize=1", "-ViewOnly=0", "-ReconnectOnError=0",
        "-AlertOnFatalError=0", "-AcceptClipboard=0", "-SendClipboard=0",
        "-SetPrimary=0", "-SendPrimary=0", "-MenuKey=None", str(path),
    ]


@contextmanager
def _process(args, env, **options):
    # This launcher is single-threaded. Arm the child before exec, and
    # close the race where the parent died before prctl ran.
    parent = os.getpid()
    prctl = ctypes.CDLL(None).prctl

    def watch_parent():
        PR_SET_PDEATHSIG = 1
        if prctl(PR_SET_PDEATHSIG, signal.SIGKILL, 0, 0, 0) or os.getppid() != parent:
            os._exit(1)

    with subprocess.Popen(args, env=env, stdin=subprocess.DEVNULL,
                          preexec_fn=watch_parent, **options) as process:
        try:
            pidfd = os.pidfd_open(process.pid)
            try:
                yield process, pidfd
            finally:
                os.close(pidfd)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()


def _wm_ready(env):
    # A reused X server may still have the root property of a dead WM.
    # EWMH requires a live check window pointing back to itself.
    name = "_NET_SUPPORTING_WM_CHECK"
    root = subprocess.check_output(["xprop", "-root", name], env=env, timeout=2)
    if b"(WINDOW)" not in root:
        return False
    check = subprocess.run(["xprop", "-id", root.split()[-1], name],
                           capture_output=True, env=env, timeout=2)
    return check.returncode == 0 and check.stdout == root


def _window_manager(stack, env):
    # Without an EWMH window manager, FLTK can repeatedly recreate its
    # fullscreen window. Xfwm4 understands fullscreen over multiple monitors.
    # Give this outer WM its own xfconf, separate from the real desktop.
    if _wm_ready(env):
        raise RuntimeError("Select Växla at login on a separate X11 display.")
    bus, busfd = stack.enter_context(_process(
        ["dbus-daemon", "--session", "--nofork", "--print-address=1"],
        env, stdout=subprocess.PIPE))
    if not select.select([bus.stdout], [], [], 4)[0] or not (address := bus.stdout.readline().strip()):
        raise RuntimeError("Could not start the viewer’s D-Bus session.")
    env["DBUS_SESSION_BUS_ADDRESS"] = os.fsdecode(address)
    wm, wmfd = stack.enter_context(_process(
        ["xfwm4", "--sm-client-disable", "--compositor=off"], env))
    deadline = time.monotonic() + 5
    while wm.poll() is None and time.monotonic() < deadline:
        if _wm_ready(env):
            return busfd, wmfd
        time.sleep(0.05)
    raise RuntimeError("The viewer’s window manager failed to start.")


def run(directory: Path, mode: str) -> int:
    """Keep the lease open until the viewer has actually stopped."""
    if mode not in ("local", "remote"):
        raise ValueError("Unknown connection type.")
    with ExitStack() as stack:
        # xfconfd may still flush preferences after its private bus exits.
        # Keep any late writes in the user's transient logind directory.
        home = tempfile.mkdtemp(dir=directory.parent, prefix=".vaxla-viewer-")
        stack.callback(shutil.rmtree, home, ignore_errors=True)
        env = dict(os.environ, HOME=home, XDG_CONFIG_HOME=home, XDG_CACHE_HOME=home,
                   XAUTHORITY=os.environ.get("XAUTHORITY") or str(Path.home() / ".Xauthority"),
                   NO_AT_BRIDGE="1", GDK_BACKEND="x11")
        busfd, wmfd = _window_manager(stack, env)
        # Register the watcher before starting the viewer. ExitStack then
        # reaps the viewer before releasing the sleep inhibitor on lock.
        lock_fds = []
        if mode == "local":
            watcher, watchfd = stack.enter_context(_process(
                local_lock.watch(env), env, stdout=subprocess.PIPE))
            lock_fds = [watcher.stdout, watchfd]

        control = stack.enter_context(socket.socket(socket.AF_UNIX, socket.SOCK_STREAM))
        _acquire(control, directory / "control", mode)
        if select.select([control, *lock_fds], [], [], 0)[0]:
            return 0  # Revoked during startup.

        # The inherited descriptor holds the lease even if the launcher dies
        # first. The daemon waits for EOF before admitting the next display.
        child, pidfd = stack.enter_context(_process(
            _command(directory / "desktop.sock"), env, pass_fds=(control.fileno(),)))
        ready = select.select([control, pidfd, busfd, wmfd, *lock_fds], [], [])[0]
        if control in ready:
            return 0  # Any data or EOF revokes the lease.
        if lock_fds:
            if watchfd in ready:
                raise RuntimeError("The local screen lock monitor stopped. Check xss-lock.")
            if watcher.stdout in ready:
                return 0  # End only the local LightDM session.
        if pidfd in ready:
            return child.wait()
        return 1
