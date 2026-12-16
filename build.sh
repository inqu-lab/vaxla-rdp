#!/bin/sh
set -eu
umask 022
cd "$(dirname "$0")"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
dir="$work/package"
mkdir -p "$dir/DEBIAN" dist
cat > "$dir/DEBIAN/control" <<'CONTROL'
Package: vaxla-rdp
Version: 2.0.0~beta4
Architecture: all
Section: x11
Priority: optional
Maintainer: Vaxla Project <vaxla@localhost.invalid>
Depends: python3 (>= 3.9), systemd, libpam-systemd, dbus-user-session, xrdp (>= 0.9.21), xorgxrdp (>= 0.9.19), tigervnc-standalone-server (>= 1.13), tigervnc-viewer (>= 1.13), xfce4-session, xfwm4, xfce4-panel, xfdesktop4, dbus-daemon, xauth, x11-utils, x11-xserver-utils, xss-lock
Description: Persistent Xfce desktop with exclusive local or xRDP viewing
CONTROL
for module in vaxlad.py desktop.py viewer.py local_lock.py; do
    install -Dm644 "$module" "$dir/usr/lib/vaxla-rdp/$module"
done
install -Dm755 vaxla-rdp "$dir/usr/lib/vaxla-rdp/vaxla-rdp"
install -Dm755 vaxla-rdp-session "$dir/usr/bin/vaxla-rdp-session"
ln -s ../lib/vaxla-rdp/vaxla-rdp "$dir/usr/bin/vaxla-rdp"
install -Dm644 vaxlad.service "$dir/usr/lib/systemd/user/vaxlad.service"
install -Dm644 vaxla-rdp.desktop "$dir/usr/share/xsessions/vaxla-rdp.desktop"
install -Dm644 vaxla-disconnect.desktop "$dir/usr/share/applications/vaxla-disconnect.desktop"
install -Dm644 README.md "$dir/usr/share/doc/vaxla-rdp/README.md"
dpkg-deb --root-owner-group --build "$dir" dist/
