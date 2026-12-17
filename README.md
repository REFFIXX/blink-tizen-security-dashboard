<p align="center">
  <img src="docs/logo.png" alt="Blink / Live" width="100%">
</p>

<h1 align="center">Blink / Live</h1>

<p align="center">
  Live Blink cameras on a Samsung TV.<br>
  One command starts the bridge. The TV app is the remote.
</p>

<p align="center">
  <img alt="GPL-3.0" src="https://img.shields.io/badge/license-GPL--3.0-ffd866?style=flat-square">
  <img alt="Tizen 6.0" src="https://img.shields.io/badge/Tizen-6.0%20TV-ff6188?style=flat-square">
  <img alt="Docker" src="https://img.shields.io/badge/bridge-Docker-78dce8?style=flat-square">
</p>

You need Docker on a computer that stays on, the TV on the same Wi-Fi, and a Windows PC with [Apps2Samsung](https://github.com/Apps2Samsung/Apps2Samsung). The Windows PC can be the computer that runs the bridge.

<p align="center">
  <img src="docs/screenshots/home.png" alt="Camera dashboard" width="100%">
</p>

## 1. Start the bridge

Linux, one line. It starts the bridge and prints the address to open on your phone:

```bash
docker run -d --name blink-live --restart unless-stopped -p 8099:8099 -v blink-live-data:/data ghcr.io/reffixx/blink-tizen-security-dashboard:latest && echo "Pair at http://$(hostname -I | awk '{print $1}'):8099/setup"
```

The same command on a Mac, with the Wi-Fi address:

```bash
docker run -d --name blink-live --restart unless-stopped -p 8099:8099 -v blink-live-data:/data ghcr.io/reffixx/blink-tizen-security-dashboard:latest && echo "Pair at http://$(ipconfig getifaddr en0):8099/setup"
```

Windows PowerShell:

```powershell
docker run -d --name blink-live --restart unless-stopped -p 8099:8099 -v blink-live-data:/data ghcr.io/reffixx/blink-tizen-security-dashboard:latest
```

Then open `http://YOUR-PC-IP:8099/setup`. That IP is the one in Windows network settings, the same kind of address the TV already uses for other devices.

The printed address has to be one the TV can open. On WSL2, use the Windows PC's Wi-Fi address when the printed one starts with `172.`.

Leave this computer awake. The Blink login stays in the `blink-live-data` volume.

## 2. Link the Blink account

Open the pairing address from step 1 on your phone. Sign in with the Blink account that owns the cameras. Blink emails a code. Enter that code on the same page. The bridge stores a refresh token and does not save the password.

The page lists the cameras when linking works.

<p align="center">
  <img src="docs/screenshots/setup.png" alt="Pairing page" width="72%">
</p>

## 3. Install the app

On the TV:

1. Open **Apps**.
2. Highlight any app and enter **12345**.
3. Turn **Developer mode** on.
4. Enter the IP of the Windows PC that will run Apps2Samsung. That is the install PC, which is a different question from the bridge address.
5. Reboot the TV when it asks.

Download [BlinkLive.wgt](https://github.com/REFFIXX/blink-tizen-security-dashboard/releases/latest/download/BlinkLive.wgt). In Apps2Samsung, select the TV, choose **Custom WGT**, and install that file. Open **Blink Live**.

The file is unsigned. Apps2Samsung signs it for your TV. A signed file from this repo would only install on the TV that created the certificate.

## 4. Tell the TV where the bridge is

1. Press the **red** button.
2. Enter the bridge address from step 1, without `/setup`. Example: `http://192.168.1.20:8099`
3. Choose **Save & reconnect**.

If Apps2Samsung asks for the bridge address before it installs, paste that same address there. The red button is how you change it later.

Press **OK** on a camera. The first picture takes a few seconds while Blink wakes the camera. A live view lasts about five minutes, then the app opens a new one. That limit is Blink's.

<p align="center">
  <img src="docs/screenshots/viewer.png" alt="Full-screen live view" width="100%">
</p>

## Remote

| Screen | Key | What it does |
|---|---|---|
| Home | Arrows | Move between cameras |
| Home | OK | Open live view |
| Home | Red | Bridge address, token, audio channel |
| Live | Left / Right | Previous / next camera |
| Live | OK | Sound hint. Volume is the TV volume |
| Live | Back | Return to the cameras |
| Anywhere | Back, twice | Leave the app |

Closing a camera leaves the relay up for about 30 seconds, so opening it again is quick. After that the bridge hangs up and a battery camera can sleep.

## When something is wrong

| What you see | What to do |
|---|---|
| **No bridge address** | Press red and enter `http://` plus the computer's IP plus `:8099`. |
| **Bridge offline** | On the computer: `curl http://127.0.0.1:8099/api/health` and `docker logs --tail 100 blink-live`. The TV and the computer must be on the same network, with client isolation off. |
| **Link your Blink account** | Finish step 2, then press OK on the TV. |
| **No picture** | Close any live view in the phone app. Blink allows one live view at a time. The camera also has to be online. |
| **Picture, no sound** | Raise the TV volume. In settings, try audio channel 2. `NO AUDIO` means the camera sent no AAC track. |
| **Stream stops near five minutes** | Expected. The app reconnects. A battery camera wakes again. |
| **Sign-in failed** on the pairing page | Check the email, password, and the emailed code. A wrong password does not unlink an account that is already working. |
| Install error `[118, -4]` | The certificate does not cover this TV. Use Apps2Samsung Custom WGT and accept its signing prompt. |
| Install error `[118, -19]` | Use the `BlinkLive.wgt` from this project. Its package id is `BlinkLive1`. If an older copy was signed by a different certificate, uninstall it first, then install again and enter the bridge address again. |

Follow the log:

```bash
docker logs -f blink-live
```

## Update

The TV keeps the address you saved. Updating the bridge does not require a new app.

```bash
docker pull ghcr.io/reffixx/blink-tizen-security-dashboard:latest
docker rm -f blink-live
```

Run the command from step 1 again. The `blink-live-data` volume keeps the Blink login.

Install a new `.wgt` only when you want a newer TV app. Version 1.1.0 is the one that can switch the audio channel back to channel 1 from the remote.

## From the git repo

Cloning is for a local build, or for changing the port and the timezone in `.env`:

```bash
git clone https://github.com/REFFIXX/blink-tizen-security-dashboard.git
cd blink-tizen-security-dashboard
docker compose up -d --build
./scripts/bridge-url.sh
```

Build the same unsigned widget the release ships:

```bash
python3 scripts/build_wgt.py
```

The file is `dist/BlinkLive.wgt`.

## Optional token

On a network other people can reach, set a long random token. Do not publish port 8099 on your router. Anyone who can open the pairing page can unlink the account.

```bash
docker rm -f blink-live
docker run -d --name blink-live --restart unless-stopped -p 8099:8099 -e BRIDGE_TOKEN=a-long-random-string -v blink-live-data:/data ghcr.io/reffixx/blink-tizen-security-dashboard:latest
```

Enter that same string in the TV settings, in **API token**.

## How it works

Blink has no local RTSP stream. The bridge uses Blink's own live-view relay and keeps the rest on your LAN.

```text
Blink camera
    │  encrypted IMMIS relay (Blink cloud)
    ▼
bridge :8099
    ├─ raw MPEG-TS  → TV player, tried first
    ├─ HLS          → TV player, if the TV rejects raw TS
    └─ fragmented MP4 over WebSocket → a desktop browser
```

Audio is listen-only. The bridge does not record.

## Development

```bash
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
.venv/bin/python -m unittest discover -s tests -v
./scripts/dev.sh
```

The mock bridge listens on <http://127.0.0.1:8098/app/>. It needs no Blink account.

## Credits

- [blinkpy](https://github.com/fronzbot/blinkpy) (MIT) for the Blink API and the IMMIS relay
- [blink2video](https://github.com/nico579/blink2video) (GPL-3.0) for the live-view and ffmpeg approach this bridge was built from
- [blink-liveview-middleware](https://github.com/amattu2/blink-liveview-middleware) and [immi2mpeg](https://github.com/Wilkware/immi2mpeg) for the protocol notes
- [Apps2Samsung](https://github.com/Apps2Samsung/Apps2Samsung) for installing the package
- Monokai Pro by Wimer Hazenberg for the palette

GPL-3.0. See [`LICENSE`](LICENSE) and [`NOTICE.md`](NOTICE.md). Not affiliated with Blink, Amazon, Samsung, or Tizen.
