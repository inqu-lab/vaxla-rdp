# Växla 2.0 for Ubuntu with Xfce

**Beta 4 for Ubuntu 24.04 LTS, X11 and LightDM.** Choose **Växla 2.0** at the Ubuntu login screen and sign in once. Your Xfce desktop opens directly, without a second xRDP login or a local FreeRDP client. From another computer, use a standard RDP client and the same Linux account.

Växla creates a persistent desktop. It cannot move applications already running in a regular Xfce session or Växla 1.0.2 into that desktop. **Test with non-sensitive content first.** Verify the complete handoff with LightDM, a real remote login and all your physical monitors before using it for private work.

**New in beta 4** — Both viewers now use full color and lossless encoding inside the host. For color errors or blocks over RDP, try the [Remmina profile or FreeRDP settings](#linux-rdp-clients).

The local viewer disconnects after five minutes without input and when systemd-logind signals sleep. [Check lingering and test automatic locking](#automatic-local-locking) before leaving work open.

## Prepare the host

- Install Växla on the computer you want to control. Use a personal account with a password. Disable automatic and passwordless local login so the desktop cannot reopen locally when the remote viewer takes over.
- **Before installation**, restrict incoming RDP connections to a trusted network or VPN. Ubuntu may start xRDP automatically on TCP port 3389 during installation. Keep this port off the public internet. Växla leaves your firewall, PAM and global xRDP settings unchanged.
- Before upgrading from **1.0.2 or beta 1**, save your work and choose **Log Out** inside Växla's Xfce desktop. Log out of any older xRDP desktops too. Closing the RDP window only disconnects the client. Install from a regular local Xfce session using the same account. The package upgrade affects the whole computer, so each existing Växla user needs to update their startup script.
- Check that LightDM offers a regular Xfce session in case you need to switch back.

## Install or upgrade

Use the directory containing the downloaded package. To build it yourself, see [Build and test](#build-and-test). Ubuntu installs dependencies from its package repositories. Enable Ubuntu Universe for xRDP and TigerVNC.

```sh
sudo apt install --no-install-recommends ./vaxla-rdp_2.0.0~beta4_all.deb
```

**Upgrading from beta 2 or beta 3** keeps your startup script. Skip the deactivate step. Check that lingering is enabled before disconnecting. Choose **Disconnect Växla** inside the desktop and sign in again to start the updated viewer. Simply closing the RDP client can leave the old viewer running. The existing Xfce desktop can stay open.

If you are **upgrading from 1.0.2 or beta 1**, run the following command once after installing beta 4 to remove the previous unmodified Växla startup script. The activation step below creates the new script. Växla leaves custom files and symbolic links untouched. If you have your own `~/startwm.sh`, review and back it up before deciding whether to replace it.

```sh
vaxla-rdp deactivate
```

**For all installations**, check whether the account already has `Linger=yes`. Run the second command only if the result is `Linger=no`.

```sh
loginctl show-user "$USER" -p Linger
sudo loginctl enable-linger "$USER"
```

Lingering starts your systemd user manager at boot and allows background services for this account to keep running after logout. Växla starts the desktop on the first connection. Without lingering, disconnecting the last viewer may close applications with unsaved work. If Växla cannot verify lingering, it warns you at local login. The warning returns to the login screen after 30 seconds unless you choose Continue.

Activate Växla for your account and check the configuration.

```sh
vaxla-rdp activate
vaxla-rdp check
```

Activation creates `~/startwm.sh` and reloads your systemd user configuration. Save the SHA-256 fingerprint of the xRDP certificate for comparison when connecting remotely. Before the first login, the check should report that no Växla desktop is running.

## Use Växla

1. **Sign in locally.** Log out of regular Xfce. Choose **Växla 2.0** in LightDM and sign in as usual. The desktop should open immediately. Xfce's own screen lock may still ask you to unlock the desktop after inactivity.
2. **Connect remotely.** Use Windows Remote Desktop or Remmina with TLS and verify the host certificate. Choose **Xorg** if asked and sign in with the same account. Disable automatic reconnection in the client to prevent it from reclaiming the desktop. Each new viewer replaces the previous one.
3. **Return to the computer.** Sign in to **Växla 2.0** again. Your applications should still be open and the remote client should disconnect.
4. **Leave applications running.** Choose **Disconnect Växla** in the Xfce applications menu or run `vaxla-rdp disconnect` in a terminal inside Växla. You can also close the RDP window. In that case, xRDP may keep its viewer running until the next handoff.
5. **End the desktop session.** Save your work and choose **Log Out** in Xfce. This closes your applications. Rebooting, losing power or stopping the user service also ends the desktop session.

Avoid running regular Xfce alongside Växla on the same account. For multiple monitors, enable extended desktop mode before connecting. On Windows, use `mstsc /multimon`. Check `allow_multimon=true` under `[Globals]` in `/etc/xrdp/xrdp.ini` and run `xrandr --listmonitors` inside Växla to verify the layout.

Resolution and monitor placement depend on both viewers. Mixed display scaling, audio, device redirection and graphics performance remain unverified. Clipboard sharing between the viewer and the virtual desktop is disabled.

## Display quality

Växla uses full-color, lossless Tight encoding over the host's private Unix socket. It disables JPEG and adaptive color reduction for both the physical viewer and the viewer inside xRDP. This can move more data within the host, especially during video playback. The RDP connection uses its own compression and display settings.

### Linux RDP clients

If colors look wrong or you see blocks only over RDP, try **24-bit color and WAN** on the computer you connect from. Close the current RDP connection and start a new one so the client negotiates the settings again. You can leave your applications open. No server update is required.

**Remmina** — Duplicate your connection and set **Colour depth** to **True colour (24 bpp)** and **Network connection type** to **WAN**, even on a local network. Turn off scaling and automatic reconnection. Keep TLS enabled.

Alternatively, save the [Remmina profile](https://github.com/inqu-lab/vaxla-rdp/blob/vaxla-2.0/clients/vaxla-true-color.remmina) on the client. Replace `vaxla-host.invalid` in the file with the same hostname or IP address you normally use. From the directory containing the file, run the following command.

```sh
remmina -c "$PWD/vaxla-true-color.remmina"
```

The profile opens full screen at the client's resolution. It disables clipboard sharing and password storage. If you use an SSH tunnel or gateway, keep those settings in a copy of your existing connection.

**FreeRDP** — Replace `HOST` and `USERNAME` with the host address and your Linux username. Use `xfreerdp` for FreeRDP 2.

```sh
xfreerdp3 /v:HOST /u:USERNAME /sec:tls /network:wan /bpp:24 /f -auto-reconnect -clipboard
```

With either client, verify the certificate fingerprint against `vaxla-rdp check` on the host. Leave the domain empty for a local Linux account. Enter the password when prompted in the terminal, client or xRDP login screen.

24-bit color preserves eight bits each for red, green and blue. On [xRDP 0.9.24](https://github.com/neutrinolabs/xrdp/blob/v0.9.24/xrdp/xrdp_encoder.c#L60-L109), WAN avoids the LAN encoding path that can use RemoteFX. The connection may use more bandwidth during motion. If performance suffers, try a smaller desktop resolution without stretching the image.

### Scaling and sharpness

If text still looks blurry, check the following.

- Set each physical monitor to its native resolution. Run `xrandr --listmonitors` inside Växla to compare the desktop layout with the active displays.
- For remote access, connect at the resolution you intend to use. Check the RDP client's color depth and try a full-screen connection without stretching a smaller desktop to fit a larger window.
- To compare local and remote rendering, keep the same text document open and switch viewers. If only the remote view is blurry, check the RDP client's scaling and encoding settings.

## Automatic local locking

Växla runs `xss-lock` on the physical X11 display. When the idle timer expires or systemd-logind announces suspend or hibernation, Växla closes the local viewer and ends its LightDM session. Sign in to **Växla 2.0** again to return to the same applications. A separate lock inside Xfce may still ask for its own unlock. Use **Disconnect Växla** to lock immediately.

**Disable automatic and passwordless login and confirm `Linger=yes` first.** Automatic login could reopen the viewer. Without lingering, the last disconnect can stop your desktop and lose unsaved changes. Check lingering and the idle timeout with `loginctl show-user "$USER" -p Linger` and `vaxla-rdp check`.

The default timeout is 300 seconds. To set it to ten minutes, run the following commands as the user who signs in locally.

```sh
mkdir -p "${XDG_CONFIG_HOME:-$HOME/.config}/vaxla"
printf '%s\n' 600 > "${XDG_CONFIG_HOME:-$HOME/.config}/vaxla/idle-seconds"
```

Use a whole number from 1 to 32767 seconds. The file is read at the next local login. Removing the file restores the default. The timer measures input on the physical display. It does not apply to a remote viewer. Putting the host to sleep can still interrupt network connections.

Test with a disposable document. Leave the local computer idle past the timeout, then check every monitor and confirm that keyboard or mouse activity cannot reopen the desktop without authentication. Sign in again and check that your document is still open. Repeat after suspending and waking the computer. If either test fails, use **Disconnect Växla**, check that LightDM requires authentication and avoid leaving private work on the screen. Sleep locking relies on the systemd-logind sleep notification and a working local X11 session.

## Verify screen privacy

1. In a local Växla session, open a text editor. Type a harmless line and leave it unsaved. Run `vaxla-rdp check` and note the desktop display number.
2. Connect remotely. Verify that the window, text and display number are unchanged. Check **every physical monitor**. Each should show the login screen or be blank, and the computer should require a login to regain access.
3. Type a second line remotely. It must remain hidden on every physical monitor. Check that the local keyboard and mouse cannot control the remote desktop.
4. Sign in locally again. Both lines should still be present, and the remote client should disconnect. Also try disconnecting, waiting one minute and signing back in.

If any check fails, stop using Växla for private work. Växla cannot tell what a physical monitor shows. Its privacy controls protect against viewing from a disconnected client. The design trusts administrators and processes running under the same Linux account.

## How it works

```text
LightDM → local viewer ───┐
                          ├─ vaxlad → Xtigervnc → Xfce and your applications
xRDP → Xorg → viewer ─────┘
```

- `vaxlad.service` runs under your own account as a systemd user service. It manages a virtual X11 display with its own Xauthority file and a separate D-Bus session for Xfce. The desktop can outlive both the local login and xRDP's Xorg session.
- Both connections use a full-screen TigerVNC viewer with a separate Xfwm4 window manager. VNC traffic stays on a private Unix socket in `/run/user/<uid>/vaxla/` with directory permissions `0700`. Neither VNC nor the virtual X11 display listens on TCP. Växla never receives your account password.
- The service checks the connecting user's ID. During a handoff, it asks the previous viewer to exit and waits for the control connection to close. If that times out, the service refuses the handoff. TigerVNC also rejects simultaneous sharing.
- The local viewer is the LightDM session. When it exits, LightDM should return to the login screen. After normal remote authentication, xrdp-sesman launches the remote viewer through `~/startwm.sh`. Closing the outer Xorg session leaves the applications in Växla running.

## Troubleshooting

```sh
vaxla-rdp check
systemctl --user status vaxlad.service
journalctl --user -u vaxlad.service -b -n 60
loginctl show-user "$USER" -p Linger
```

- **Viewer status.** `local` and `remote` identify the viewer holding access. A disconnected xRDP session can still show `remote` without a live network connection. `idle` means no viewer is attached.
- **The login screen returns immediately.** Use regular Xfce or a text console to check that your systemd user manager and D-Bus are running, that `~/startwm.sh` is executable and that Växla is active for the correct account. Never run Växla with sudo.
- **The remote desktop is different.** Save your work and log out of any older xRDP sessions. Check for `EnableUserWindowManager=true` and `UserWindowManager=startwm.sh` under `[Globals]` in `/etc/xrdp/sesman.ini`. Use the Xorg profile in `/etc/xrdp/xrdp.ini`.
- **Certificate errors.** Check the xRDP log and make sure the `xrdp` service account can read the key, usually through the `ssl-cert` group. Keep the private key inaccessible to your regular account. Redact usernames and addresses before sharing logs.

## Uninstall or return to 1.0.2

Save everything and log out **from inside Växla's Xfce desktop**. Sign in locally to regular Xfce. Check that `vaxlad.service` has stopped. Removing Växla leaves xRDP and its network service installed.

```sh
vaxla-rdp deactivate
sudo apt remove vaxla-rdp
systemctl --user daemon-reload
```

If you enabled lingering for Växla and no other services need it, restore the previous setting with `sudo loginctl disable-linger "$USER"`.

To return to 1.0.2, install the old package and use its original Swedish activation command.

```sh
sudo apt install ./vaxla-rdp_1.0.2_all.deb
vaxla-rdp aktivera
```

## Build and test

Run these commands from the 2.0 source directory with Python 3 and `dpkg-deb` installed. The package is written to `dist/`.

```sh
python3 test.py
./build.sh
cd dist
```

The optional graphics test requires the package's runtime dependencies plus `xvfb`, `xdotool` and `procps`. For `--lock`, also install `python3-gi` and `gir1.2-glib-2.0`. For `--quality`, install `python3-tk` and `python3-pil` with XCB support. Run these commands as a regular user in a test environment, from the source directory.

```sh
python3 integration.py
python3 integration.py --dual
python3 integration.py --lock
python3 integration.py --quality
python3 integration.py --dual --lock --quality
```

The test launches real Xfce with a temporary home directory and virtual monitors. It checks that the same window survives two handoffs, verifies resolution, input, disconnection and X11 access controls, and checks that Xtigervnc has no TCP sockets. The dual-monitor test switches from two 960 × 720 displays to one 1024 × 768 display and back.

The quality test draws a 512 × 224 pattern with colored text, fine lines and gradients on the private Xfce desktop. It compares all 114,688 RGB pixels with the corresponding region in each viewer before and after the handoffs. This measures the internal display path up to the viewer, before any RDP network encoding or monitor scaling.

A separate manual loopback test displayed the same pattern on xorgxrdp 0.9.19 through xRDP 0.9.24 with TLS. At 1024 × 768 without scaling, all 114,688 pixels matched in Remmina 1.4.43, FreeRDP 2.11.5 and FreeRDP 3.5.0 with the [Linux RDP settings](#linux-rdp-clients). Forcing RemoteFX and LAN in Remmina changed 98,432 pixels. FreeRDP 3.5.0 also matched at its defaults. The results describe a static test image on virtual displays. They do not measure performance over a real network.

The lock test uses real X11 idle events and a private D-Bus service that simulates logind's sleep signal and delay inhibitor. It checks that local input resets the timer, the viewer closes, the open application survives and the remote viewer ignores the local timer. It does not suspend the test computer.

The graphics test ran on Debian 13 with TigerVNC 1.15 and Ubuntu 24.04's TigerVNC 1.13.1. The dual-monitor test also passed with 1.13.1. The tests start the service code directly. They do not cover systemd login, PAM, LightDM, RDP over a network or physical monitors.
