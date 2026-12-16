import os
from pathlib import Path
import select
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import viewer


class ViewerTests(unittest.TestCase):
    def test_only_socket_with_private_fullscreen_options(self):
        with self.assertRaises(OSError):
            viewer._command(Path(__file__).resolve())
        path = Path("/run/user/1000/vaxla/desktop.sock")
        with patch.object(Path, "is_socket", return_value=True):
            args = viewer._command(path)
        self.assertEqual(args[0], "xtigervncviewer")
        self.assertEqual(args[-1], str(path))
        for flag in ("FullScreen=1", "FullScreenMode=All", "RemoteResize=1",
                     "AutoSelect=0", "FullColor=1", "PreferredEncoding=Tight",
                     "NoJPEG=1", "CustomCompressLevel=1", "CompressLevel=0",
                     "Shared=0", "ReconnectOnError=0", "MenuKey=None",
                     "AcceptClipboard=0", "SendClipboard=0", "SendPrimary=0", "SetPrimary=0"):
            self.assertIn("-" + flag, args)

    @patch("viewer.time.sleep")
    def test_startup_retry_and_complete_handshake(self, sleep):
        sock = Mock()
        sock.connect.side_effect = [FileNotFoundError(), ConnectionRefusedError(), None]
        sock.recv.side_effect = [b"O", b"K", b"\n"]
        viewer._acquire(sock, "/control", "remote")
        self.assertEqual(sleep.call_count, 2)
        sock.sendall.assert_called_once_with(b"remote\n")

    @patch("viewer.subprocess.run")
    @patch("viewer.subprocess.check_output")
    def test_stale_wm_property_on_reused_x_server(self, prop, check):
        prop.return_value = b"_NET_SUPPORTING_WM_CHECK(WINDOW): window id # 0x123\n"
        check.return_value = subprocess.CompletedProcess([], 1, b"")
        self.assertFalse(viewer._wm_ready({}))
        check.return_value = subprocess.CompletedProcess([], 0, prop.return_value)
        self.assertTrue(viewer._wm_ready({}))

    @patch("viewer._window_manager", return_value=(0, 0))
    @patch("viewer._command")
    @patch("viewer.local_lock.watch", return_value=["sleep", "10"])
    def test_rejection_and_early_revocation(self, watch, command, wm):
        for reply in (b"BUSY\n", b"OK", b"OK\nSTOP", b"OK\n"):
            directory = Path(tempfile.gettempdir()) / "private"
            local, daemon = socket.socketpair()
            with local, daemon, patch.object(socket.socket, "connect"), \
                    patch("viewer.socket.socket", return_value=local):
                daemon.sendall(reply)
                daemon.shutdown(socket.SHUT_WR)
                if reply.startswith(b"OK\n"):
                    self.assertEqual(viewer.run(directory, "local"), 0)
                else:
                    with self.assertRaises(ConnectionError):
                        viewer.run(directory, "local")
                self.assertEqual(daemon.recv(100), b"local\n")
                command.assert_not_called()

    def test_process_cleanup_on_exception(self):
        with self.assertRaisesRegex(RuntimeError, "test"):
            with viewer._process([sys.executable, "-c", "import time; time.sleep(10)"],
                                 os.environ) as (proc, _):
                raise RuntimeError("test")
        self.assertIsNotNone(proc.returncode)

    def test_process_cannot_outlive_launcher(self):
        # A surviving child would keep the stdout pipe open until its sleep ends.
        script = """
import os, sys, viewer
with viewer._process([sys.executable, "-c", "import time; print('ready', flush=True); time.sleep(10)"],
                     os.environ) as (child, _):
    child.wait()
"""
        with subprocess.Popen([sys.executable, "-c", script], cwd=Path(__file__).parent,
                              stdout=subprocess.PIPE) as launcher:
            try:
                self.assertTrue(select.select([launcher.stdout], [], [], 4)[0])
                self.assertEqual(launcher.stdout.readline(), b"ready\n")
            finally:
                launcher.kill()
            self.assertTrue(select.select([launcher.stdout], [], [], 2)[0])
            self.assertEqual(launcher.stdout.read(), b"")


if __name__ == "__main__":
    unittest.main()
