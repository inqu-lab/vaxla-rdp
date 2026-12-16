"""Växlas virtuella skrivbord. Visarna kan bytas utan att Xfce avslutas."""

import os
from pathlib import Path
import secrets
import select
import signal
import stat
import subprocess


def _display():
    # Leave low displays to LightDM and xrdp-sesman. Xtigervnc must confirm
    # that it actually obtained this display before we let Xfce connect.
    for _ in range(32):
        number = 1000 + secrets.randbelow(9000)
        if not (Path(f"/tmp/.X11-unix/X{number}").exists()
                or Path(f"/tmp/.X{number}-lock").exists()):
            return f":{number}"
    raise RuntimeError("Hittade ingen ledig X-skärm.")


def _stop(process):
    if process is None or process.poll() is not None:
        return
    # Include the private D-Bus daemon and Xfce in the termination request.
    try:
        os.killpg(process.pid, signal.SIGTERM)
        process.wait(timeout=3)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.wait()
    except ProcessLookupError:
        process.wait()


class Desktop:
    """One desktop per user, owned by a single systemd user service."""

    def __init__(self, directory: Path):
        self.socket = directory / "desktop.sock"
        self.authority = directory / "Xauthority"
        self.display = _display()
        self.server = self.session = None

    def _start_server(self):
        self.socket.unlink(missing_ok=True)
        self.authority.unlink(missing_ok=True)
        self.authority.touch(mode=0o600)
        # A fresh MIT cookie for X11, independent of both outer X sessions.
        # Do not expose it in the command line or modify ~/.Xauthority.
        subprocess.run(["xauth", "-i", "-f", self.authority],
                       input=f"add {self.display} . {secrets.token_hex(16)}\n",
                       text=True, check=True, timeout=5)
        if not self.authority.stat().st_size:
            raise RuntimeError("Kunde inte skapa X11-behörighet för Växla.")

        # RFB relies on filesystem access to a private socket. Both TCP
        # listeners (RFB and X11) must stay disabled.
        read_fd, write_fd = os.pipe()
        with os.fdopen(read_fd, "rb") as ready:
            with os.fdopen(write_fd, "wb"):
                self.server = subprocess.Popen([
                    "Xtigervnc", self.display, "-displayfd", str(write_fd),
                    "-auth", self.authority, "-nolisten", "tcp", "-noreset",
                    "-rfbport", "-1", "-rfbunixpath", self.socket,
                    "-SecurityTypes", "None", "-NeverShared", "-DisconnectClients=0",
                    "-AcceptCutText=0", "-SendCutText=0",
                    "-geometry", "1600x900", "-depth", "24",
                ], pass_fds=(write_fd,), start_new_session=True)
            if (not select.select([ready], [], [], 8)[0]
                    or ready.readline(16) != f"{self.display[1:]}\n".encode()):
                raise RuntimeError("Xtigervnc kunde inte starta Växlas X-skärm.")
        info = self.socket.lstat()
        if (not stat.S_ISSOCK(info.st_mode) or info.st_uid != os.getuid()
                or info.st_mode & 0o077):
            raise RuntimeError("Osäker åtkomst till Växlas visningsuttag.")

    def __enter__(self):
        try:
            self._start_server()
            env = os.environ.copy()
            for name in ("SESSION_MANAGER", "DBUS_SESSION_BUS_ADDRESS", "WAYLAND_DISPLAY",
                         "XRDP_SESSION", "XDG_SESSION_ID", "XDG_SEAT", "XDG_VTNR"):
                env.pop(name, None)
            env.update(DISPLAY=self.display, XAUTHORITY=str(self.authority),
                       XDG_SESSION_TYPE="x11", XDG_CURRENT_DESKTOP="XFCE",
                       XDG_SESSION_DESKTOP="xfce", DESKTOP_SESSION="xfce",
                       XDG_MENU_PREFIX="xfce-", VAXLA_SESSION="1")
            self.session = subprocess.Popen(
                ["dbus-run-session", "--", "xfce4-session"], env=env, start_new_session=True)
            return self
        except BaseException:
            self.close()
            raise

    def alive(self):
        return (self.session is not None and self.session.poll() is None
                and self.server.poll() is None)

    def close(self):
        _stop(self.session)
        _stop(self.server)
        self.socket.unlink(missing_ok=True)
        self.authority.unlink(missing_ok=True)

    def __exit__(self, *exc):
        self.close()
