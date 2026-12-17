<p align="center">
  <img src="docs/logo.png" alt="Blink / Live" width="100%">
</p>

<h1 align="center">Blink / Live</h1>

<p align="center">
  Live Blink cameras on a Samsung TV.<br>
  The bridge runs in Docker on your LAN. The TV app is the remote.
</p>

<p align="center">
  <img alt="GPL-3.0" src="https://img.shields.io/badge/license-GPL--3.0-ffd866?style=flat-square">
  <img alt="Tizen 6.0" src="https://img.shields.io/badge/Tizen-6.0%20TV-ff6188?style=flat-square">
  <img alt="Docker" src="https://img.shields.io/badge/bridge-Docker-78dce8?style=flat-square">
</p>

Run the bridge in Docker on a host that stays up, on the same LAN as the TV. Installing the TV package uses [Apps2Samsung](https://github.com/Apps2Samsung/Apps2Samsung) on Windows.

<p align="center">
  <img src="docs/screenshots/home.png" alt="Camera dashboard" width="100%">
</p>

## 1. Start the bridge

On the Docker host:

```bash
docker run -d --name blink-live --restart unless-stopped -p 8099:8099 -v blink-live-data:/data ghcr.io/reffixx/blink-tizen-security-dashboard:latest
```

Open `http://<docker-host-lan-ip>:8099/setup` in a browser. That IP is the LAN address of the machine running Docker, on the same LAN as the TV. `-p 8099:8099` publishes the bridge on that address. A `172.` address belongs to the Docker bridge network, and the TV is not on it.

The Docker host has to stay up. Sleep stops the stream. The Blink login stays in the `blink-live-data` volume.

## 2. Link the Blink account

Open the pairing address from step 1. Sign in with the Blink account that owns the cameras. Blink emails a code. Enter that code on the same page. The bridge stores a refresh token and does not save the password.

The page lists the cameras when linking works.

<p align="center">
  <img src="docs/screenshots/setup.png" alt="Pairing page" width="72%">
</p>

## 3. Install the app

On the TV:

1. Open **Apps**.
2. Highlight any app and enter **12345**.
3. Turn **Developer mode** on.
4. For the host PC IP, enter the LAN address of the Windows machine running Apps2Samsung.
5. Reboot the TV when it asks.

Download [BlinkLive.wgt](https://github.com/REFFIXX/blink-tizen-security-dashboard/releases/latest/download/BlinkLive.wgt). In Apps2Samsung, select the TV, choose **Custom WGT**, and install that file. Open **Blink Live**.

The release file is unsigned. Apps2Samsung signs it for the TV. A distributor certificate is tied to one Samsung account, so a signed file from this repo would install only on a TV that account already covers.

## 4. Tell the TV where the bridge is

1. Press the **red** button.
2. Enter the Docker host's LAN address from step 1, with the port and without `/setup`. Example: `http://192.168.1.20:8099`
3. Choose **Save & reconnect**.

If Apps2Samsung asks for the bridge address before install, paste that same URL. The red button changes it later.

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
| **No bridge address** | Press red and enter `http://` plus the Docker host's LAN IP plus `:8099`. |
| **Bridge offline** | On the Docker host: `curl http://127.0.0.1:8099/api/health` and `docker logs --tail 100 blink-live`. The TV has to reach that host on the LAN. A guest network or AP client isolation blocks it. |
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

The TV keeps the saved bridge address. A bridge update does not need a new app.

```bash
docker pull ghcr.io/reffixx/blink-tizen-security-dashboard:latest
docker rm -f blink-live
```

Run the command from step 1 again. The `blink-live-data` volume keeps the Blink login.

Install a new `.wgt` when you want a newer TV app.

## From the git repo

Clone when you want to build the image yourself, or change the port and timezone in `.env`:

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

If other devices on the LAN should not be able to call the bridge, set a long random token. Do not forward port 8099 on the router. Anyone who can open the pairing page can unlink the account.

```bash
docker rm -f blink-live
docker run -d --name blink-live --restart unless-stopped -p 8099:8099 -e BRIDGE_TOKEN=a-long-random-string -v blink-live-data:/data ghcr.io/reffixx/blink-tizen-security-dashboard:latest
```

Enter that same string in the TV settings, in **API token**.

## How it works

Blink has no local RTSP stream. The bridge uses Blink's own live-view relay and keeps the rest on the LAN.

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
