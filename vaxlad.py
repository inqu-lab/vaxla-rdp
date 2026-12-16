#!/usr/bin/python3
"""One persistent desktop and at most one viewer per systemd user manager."""
import os
from pathlib import Path
import select
import socket
import stat
import struct
import subprocess
import sys

from desktop import Desktop


def runtime():
    # systemd's %t is independent of DISPLAY and the private Xfce D-Bus.
    return Path("/run/user") / str(os.getuid()) / "vaxla"


def same_user(conn):
    creds = conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("iII"))
    return struct.unpack("iII", creds)[1] == os.getuid()


def request(conn):
    data = b""
    while len(data) < 16:
        part = conn.recv(16 - len(data))
        if not part:
            break
        data += part
        if b"\n" in data:
            return data
    return b""


class Seat:
    """The client holds the connection until its viewer has been reaped."""
    def __init__(self, desktop):
        self.desktop = desktop
        self.owner = None
        self.mode = None

    def close(self):
        if self.owner:
            self.owner.close()
            self.owner = self.mode = None

    def release(self, timeout=5):
        if self.owner is None:
            return True
        # Signal the launcher. Until the peer closes, retain the old lease
        # even if this handoff times out. Don't grant two simultaneous views.
        try:
            self.owner.shutdown(socket.SHUT_WR)
        except OSError:
            pass
        self.owner.settimeout(timeout)
        try:
            if self.owner.recv(1):
                return False
        except (ConnectionResetError, ConnectionAbortedError):
            pass
        except OSError:
            return False
        self.close()
        return True

    def accept(self, client):
        try:
            if not same_user(client):
                return
            client.settimeout(2)
            action = request(client)
            if action == b"status\n":
                client.sendall(f"{self.desktop.display} {self.mode or 'idle'}\n".encode())
                return
            if action not in (b"local\n", b"remote\n", b"disconnect\n"):
                return
            if not self.release() or not self.desktop.alive():
                client.sendall(b"BUSY\n")
                return
            client.sendall(b"OK\n")
            if action != b"disconnect\n":
                self.owner, self.mode = client, action.strip().decode("ascii")
        except OSError:
            # One failed login must not bring down the running desktop.
            pass
        finally:
            if client is not self.owner:
                client.close()

    def serve(self, listener):
        try:
            while self.desktop.alive():
                inputs = [listener] + ([self.owner] if self.owner else [])
                ready, _, _ = select.select(inputs, [], [], 0.4)
                if self.owner in ready:
                    self.release()
                if listener in ready:
                    self.accept(listener.accept()[0])
        finally:
            self.close()


def serve(directory):
    if os.getuid() == 0:
        raise ValueError("Do not run Växla as root.")
    info = directory.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != 0o700):
        raise ValueError("Växla requires a private runtime directory (0700).")
    # systemd creates and removes RuntimeDirectory. Reserve the control
    # name before starting X, but don't accept clients until X is ready.
    path = directory / "control"
    with socket.socket(socket.AF_UNIX) as listener:
        listener.bind(str(path))
        try:
            with Desktop(directory) as desk:
                listener.listen(8)
                Seat(desk).serve(listener)
        finally:
            path.unlink(missing_ok=True)


if __name__ == "__main__":
    try:
        serve(runtime())
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit(f"Växla: {exc}")
