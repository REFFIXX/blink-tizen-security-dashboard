<p align="center">
  <img src="docs/logo.png" alt="Blink / Live" width="100%">
</p>

<h1 align="center">Blink / Live</h1>

<p align="center">
  Live Blink cameras on a Samsung Tizen TV.<br>
  The bridge stays on your network. The TV app is a remote-first dashboard.
</p>

<p align="center">
  <img alt="GPL-3.0" src="https://img.shields.io/badge/license-GPL--3.0-ffd866?style=flat-square">
  <img alt="Tizen 6.0" src="https://img.shields.io/badge/Tizen-6.0%20TV-ff6188?style=flat-square">
  <img alt="Docker" src="https://img.shields.io/badge/bridge-Docker-78dce8?style=flat-square">
</p>

Blink has no local RTSP or ONVIF stream. This project uses Blink's own live-view relay and keeps everything after that on your LAN: the account session, the remux, and the connection to the TV.

You need:

- A computer on the same Wi-Fi as the TV, with [Docker](https://docs.docker.com/get-docker/)
- A Samsung Tizen 6 TV (2021 models) in developer mode
- The Blink account that owns the cameras
- A Windows PC for [Apps2Samsung](https://github.com/Apps2Samsung/Apps2Samsung), which signs and installs the TV app

<p align="center">
  <img src="docs/screenshots/home.png" alt="Camera dashboard" width="100%">
</p>

## 1. Start the bridge

```bash
git clone https://github.com/REFFIXX/blink-tizen-security-dashboard.git
cd blink-tizen-security-dashboard
docker compose up -d --build
```

The first build downloads the bridge and ffmpeg. When it finishes:

```bash
docker compose ps
./scripts/bridge-url.sh
```

You should see a line like `http://192.168.1.20:8099`. That address is what the phone and the TV both use. `docker compose` reads [`.env`](.env.example) if you create one. You do not need a `.env` for a normal home network.

Check the bridge from the same computer:

```bash
curl -fsS http://127.0.0.1:8099/api/health
```

`"ok": true` means the bridge is up. `"ready": false` means Blink is not linked yet. That is the next step.

## 2. Link the Blink account

On your phone or computer, open the pairing address from the script. It looks like:

```text
http://192.168.1.20:8099/setup
```

Sign in with the Blink account that owns the cameras. Blink emails a code. Enter that code on the same page. The bridge stores the refresh token and does not write the password to disk.

The page should then list the cameras. Leave this computer awake. If it sleeps, the TV loses the stream.

<p align="center">
  <img src="docs/screenshots/setup.png" alt="Pairing page" width="72%">
</p>

## 3. Install the app on the TV

### Turn on developer mode

1. On the TV, open **Apps**.
2. Highlight any app and enter **12345** with the remote.
3. Switch **Developer mode** on.
4. Enter the IP address of the Windows PC that will run Apps2Samsung.
5. Reboot the TV when it asks.

### Install the package

Download `BlinkLive.wgt` from the [latest release](https://github.com/REFFIXX/blink-tizen-security-dashboard/releases), or build the same unsigned package yourself:

```bash
python3 scripts/build_wgt.py
```

The file is `dist/BlinkLive.wgt`. It is unsigned. Samsung ties a distributor certificate to one developer account, so a signed file from this repository would not install on your TV. Apps2Samsung signs it during install.

1. Open Apps2Samsung and select the TV.
2. Choose **Custom WGT**.
3. Select `BlinkLive.wgt`.
4. Install, then open **Blink Live** from the TV's app list.

If the TV already has Blink Live and the new install is rejected, the old app was signed by a different certificate. Uninstall it, install this package, and enter the bridge address again.

Tizen Studio can also build a signed package with your own profile:

```powershell
.\scripts\build-wgt.ps1 -Profile BlinkLive
.\scripts\install-tv.ps1 -Tv YOUR_TV_IP
```

## 4. Point the TV at the bridge

The package does not know your address. That is deliberate.

1. Open **Blink Live**.
2. Press the **red** button on the remote.
3. Enter the bridge address, including the port: `http://192.168.1.20:8099`
4. Choose **Save & reconnect**.

The TV remembers the address. You only do this again if the computer's IP changes.

Then press **OK** on a camera. The first picture usually takes a few seconds while Blink wakes the camera. Live view runs for about five minutes, then the app opens a fresh session. That limit is Blink's.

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

Closing a camera leaves the relay up for about 30 seconds, so opening that same camera again is quick. After that the bridge hangs up so a battery camera can sleep.

## If something looks wrong

| What you see | What to do |
|---|---|
| **No bridge address** | Press red and enter `http://` plus the computer's IP plus `:8099`. |
| **Bridge offline** | On the computer: `curl http://127.0.0.1:8099/api/health` and `docker compose logs --tail 100`. The TV and the computer must be on the same network, with client isolation off. |
| **Link your Blink account** | Finish step 2. Then press OK on the TV. |
| **No picture** | Close any live view in the phone app. Blink allows one live view at a time. The camera also has to be online. |
| **Picture, no sound** | Raise the TV volume. In settings, try audio channel 2. `NO AUDIO` means the camera did not send an AAC track. |
| **Stream stops near five minutes** | Expected. The app reconnects. A battery camera wakes again. |
| **Sign-in failed** on the pairing page | Check the email, password, and the emailed code. A wrong password does not unlink an account that is already working. |
| Install error `[118, -4]` | The certificate does not cover this TV. Use Apps2Samsung Custom WGT and accept partner signing. |
| Install error `[118, -19]` | The package id is wrong. Use the `BlinkLive.wgt` from this project (`BlinkLive1`). |

Logs:

```bash
docker compose logs -f blink-live
```

## Optional: a shared token

On a network other people can reach, set a long random token. Do not publish the bridge on your router. Anyone who can open the pairing page can unlink the account.

```bash
# .env
BRIDGE_TOKEN=a-long-random-string
```

```bash
docker compose up -d
```

Enter that same string in the TV settings, in **API token**. Media URLs stay open because the TV player cannot send a custom header. The session ids in those URLs are random, and the bridge is still LAN-only.

## Update an install that already works

The bridge and the TV app update separately.

```bash
git pull
docker compose up -d --build
```

The TV app you already installed keeps its saved address and keeps working against the new bridge. Install a new `.wgt` when you want the 1.1.0 remote fixes (the audio-channel control can switch back to channel 1, and a fresh package asks for the bridge address instead of trying the placeholder host).

A prebuilt image is published with each release. The tag matches the git tag, including the `v`:

```bash
docker pull ghcr.io/reffixx/blink-tizen-security-dashboard:v1.1.0
docker tag ghcr.io/reffixx/blink-tizen-security-dashboard:v1.1.0 blink-live:1.1.0
docker compose up -d
```

`:latest` is the same image. `docker compose up -d --build` still builds from this repo and does not need the pull.

## How it works

```text
Blink camera
    │  encrypted IMMIS relay (Blink cloud)
    ▼
blinkpy on the bridge
    │  MPEG-TS: H.264 + AAC, copied, not re-encoded
    ▼
bridge :8099
    ├─ raw MPEG-TS  → AVPlay   (tried first)
    ├─ HLS          → AVPlay   (if the TV rejects raw TS)
    └─ fragmented MP4 over WebSocket → desktop browsers
    ▼
Samsung Tizen TV app
```

| Path | What it is |
|---|---|
| `backend/` | The bridge: Blink session, raw TS, HLS, and the desktop WebSocket path |
| `tizen/` | The TV app. Plain JavaScript that runs on the 2021 Chromium 76 engine |
| `scripts/build_wgt.py` | Unsigned `.wgt` for Apps2Samsung |
| `scripts/build-wgt.ps1` | Signed `.wgt` when Tizen Studio is installed |
| `tools/mock_bridge.py` | A fake bridge for UI work, with no Blink account |

The bridge does not record, and it does not upload the stream anywhere except Blink's own relay, which the phone app uses too. Audio is listen-only.

## Development

```bash
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
.venv/bin/python -m unittest discover -s tests -v
./scripts/dev.sh
```

On Windows the same checks are `python -m venv .venv`, then `.venv\Scripts\python.exe`, and `.\scripts\dev.ps1`.

The mock bridge listens on <http://127.0.0.1:8098/app/>.

## Credits

- [blinkpy](https://github.com/fronzbot/blinkpy) (MIT) for the Blink API and the IMMIS relay
- [blink2video](https://github.com/nico579/blink2video) (GPL-3.0) for the live-view and ffmpeg approach this bridge was built from
- [blink-liveview-middleware](https://github.com/amattu2/blink-liveview-middleware) and [immi2mpeg](https://github.com/Wilkware/immi2mpeg) for the protocol notes
- [Apps2Samsung](https://github.com/Apps2Samsung/Apps2Samsung) for installing the package
- Monokai Pro by Wimer Hazenberg for the palette

GPL-3.0. See [`LICENSE`](LICENSE) and [`NOTICE.md`](NOTICE.md). Not affiliated with Blink, Amazon, Samsung, or Tizen.
