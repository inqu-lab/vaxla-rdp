"""Private test bus for integration.py. Never accesses the system bus."""
import os
from pathlib import Path
import signal
import sys
from gi.repository import Gio, GLib

NAME = "org.freedesktop.login1"
ROOT = "/org/freedesktop/login1"
SESSION = ROOT + "/session/test"
INFO = Gio.DBusNodeInfo.new_for_xml("""
<node>
  <interface name="org.freedesktop.login1.Manager">
    <method name="GetSession"><arg type="s"/><arg direction="out" type="o"/></method>
    <method name="Inhibit">
      <arg type="s"/><arg type="s"/><arg type="s"/><arg type="s"/>
      <arg direction="out" type="h"/>
    </method>
    <signal name="PrepareForSleep"><arg type="b"/></signal>
  </interface>
  <interface name="org.freedesktop.login1.Session">
    <method name="SetIdleHint"><arg type="b"/></method>
    <method name="SetLockedHint"><arg type="b"/></method>
    <signal name="Lock"/>
  </interface>
</node>""")


def main():
    directory = Path(sys.argv[1])
    bus = Gio.bus_get_sync(Gio.BusType.SESSION)
    marker = directory / "inhibited"

    def released(fd, condition):
        os.close(fd)
        marker.unlink(missing_ok=True)
        return False

    def method(bus, sender, path, interface, name, args, invocation):
        if name == "GetSession":
            assert args.unpack() == ("test",)
            invocation.return_value(GLib.Variant("(o)", (SESSION,)))
        elif name == "Inhibit":
            assert args.unpack()[0] == "sleep" and args.unpack()[3] == "delay"
            read, write = os.pipe()
            GLib.io_add_watch(read, GLib.PRIORITY_DEFAULT, GLib.IO_HUP, released)
            fds = Gio.UnixFDList.new()
            index = fds.append(write)
            os.close(write)
            invocation.return_value_with_unix_fd_list(GLib.Variant("(h)", (index,)), fds)
            marker.touch()
        else:
            invocation.return_value(None)

    def sleep():
        bus.emit_signal(None, ROOT, NAME + ".Manager", "PrepareForSleep",
                        GLib.Variant("(b)", (True,)))
        return True

    for path, interface in zip([ROOT, SESSION], INFO.interfaces):
        bus.register_object(path, interface, method, None, None)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, sleep)

    def ready(*_):
        (directory / "test-ready").touch()

    Gio.bus_own_name_on_connection(bus, NAME, Gio.BusNameOwnerFlags.NONE, ready, None)
    GLib.MainLoop().run()


if __name__ == "__main__":
    main()
