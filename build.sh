#!/bin/sh
set -eu
umask 022
cd "$(dirname "$0")"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
dir="$work/package"
mkdir -p "$dir/DEBIAN" dist
cat > "$dir/DEBIAN/control" <<'EOF'
Package: vaxla-rdp
Version: 1.0.2
Architecture: all
Section: x11
Priority: optional
Maintainer: Vaxla Project <vaxla@localhost.invalid>
Depends: python3 (>= 3.8), xrdp (>= 0.9.21), xorgxrdp (>= 0.9.19), freerdp3-x11 | freerdp2-x11 (>= 2.11) | freerdp-x11 (>= 3), xfce4-session, dbus-daemon, x11-utils
Description: Local fullscreen login to the same Xfce session as remote xRDP users
EOF
install -Dm755 vaxla-rdp "$dir/usr/bin/vaxla-rdp"
install -Dm755 vaxla-rdp-session "$dir/usr/bin/vaxla-rdp-session"
install -Dm644 vaxla-rdp.desktop "$dir/usr/share/xsessions/vaxla-rdp.desktop"
install -Dm644 README.md "$dir/usr/share/doc/vaxla-rdp/README.md"
dpkg-deb --root-owner-group --build "$dir" dist/
