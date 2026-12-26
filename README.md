<p align="center">
  <a href="https://github.com/REFFIXX/blink-tizen-security-dashboard/releases/latest"><img src="docs/hero.svg" alt="Blink / Live. Your Blink cameras on your Samsung TV." width="100%"></a>
</p>

<p align="center">
  <a href="https://github.com/REFFIXX/blink-tizen-security-dashboard/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/REFFIXX/blink-tizen-security-dashboard?style=flat-square&color=ff6188&label=release"></a>
  <a href="https://github.com/REFFIXX/blink-tizen-security-dashboard/actions/workflows/package.yml"><img alt="Build" src="https://img.shields.io/github/actions/workflow/status/REFFIXX/blink-tizen-security-dashboard/package.yml?branch=main&style=flat-square&color=a9dc76"></a>
  <img alt="Tizen 6.0 or newer" src="https://img.shields.io/badge/Tizen-6.0%2B-fc9867?style=flat-square">
  <img alt="Docker on amd64 and arm64" src="https://img.shields.io/badge/Docker-amd64%20%C2%B7%20arm64-78dce8?style=flat-square">
  <a href="LICENSE"><img alt="GPL-3.0" src="https://img.shields.io/badge/license-GPL--3.0-ffd866?style=flat-square"></a>
</p>

<p align="center">
  <b><a href="#quick-start">Quick start</a></b> ·
  <a href="#the-remote">Remote</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="https://github.com/REFFIXX/blink-tizen-security-dashboard/wiki">Wiki</a> ·
  <a href="CHANGELOG.md">What's new</a>
</p>

Someone rings the doorbell. Pick up the TV remote, press **OK**, and see who it is.

Blink has no app for Samsung TVs. This is one, plus the small Docker service that feeds it.

<p align="center">
  <img src="docs/demo.gif" alt="Moving between six cameras with the remote, then opening the front door live" width="100%">
</p>

<p align="center"><sub>Demo pictures. Yours will be your own cameras.</sub></p>

## What you get

- **Live picture and sound** from every camera on the account, full screen, up to 2K.
- **Made for the remote.** Arrows, OK, and keys 1–9 to jump straight to a camera.
- **Pairing with your phone.** Scan the code on the TV and sign in once.
- **Looks after itself.** It renews Blink's five-minute sessions and recovers from dropouts and reboots.
- **Easy on batteries.** One camera awake at a time, released about 30 seconds after you leave.
- **Private by design.** No extra account, no tracking, no recordings. Your password is never saved.

## Quick start

You need a Samsung TV with **Tizen 6.0 or newer** (2021 models and later), a computer that stays on and runs **Docker**, and a **Windows PC** once, to install the TV app.

### 1. Start the bridge

```bash
docker run -d --name blink-live --restart unless-stopped -p 8099:8099 -v blink-live-data:/data ghcr.io/reffixx/blink-tizen-security-dashboard:latest
```

### 2. Link your Blink account

Open `http://<docker-host-ip>:8099/setup`, sign in, and enter the code Blink emails you. Your cameras appear on the page.

> [!TIP]
> `<docker-host-ip>` is that computer's address on your home network, such as `192.168.1.20`. An address starting with `172.` is usually Docker's internal one, and the TV cannot reach it.

### 3. Install the TV app

1. On the TV, open **Apps**, type **12345**, and turn on **Developer mode**. Enter the Windows PC's address, then restart the TV.
2. Download [**BlinkLive.wgt**](https://github.com/REFFIXX/blink-tizen-security-dashboard/releases/latest/download/BlinkLive.wgt).
3. In [Apps2Samsung](https://github.com/Apps2Samsung/Apps2Samsung), select the TV, choose **Custom WGT**, and pick the file.

### 4. Connect them

Open **Blink Live** on the TV, press the **red** button, and enter `http://<docker-host-ip>:8099`. Done.

Stuck? The wiki has a [step-by-step guide](https://github.com/REFFIXX/blink-tizen-security-dashboard/wiki/Installation) and [fixes for common problems](https://github.com/REFFIXX/blink-tizen-security-dashboard/wiki/Troubleshooting).

## The remote

| Key | On the home screen | While watching |
|---|---|---|
| **Arrows** | Move between cameras | Left / Right: previous / next camera |
| **OK** | Watch live | Sound hint, or retry after an error |
| **1–9** | Watch that camera | Switch to that camera |
| **CH+ / CH−** | Next / previous camera | Next / previous camera |
| **Red** | Settings | Settings |
| **Back** | Twice to leave the app | Back to the cameras |

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/viewer.png" alt="Full-screen live view of a front door"></td>
    <td width="50%"><img src="docs/screenshots/link.png" alt="Pairing screen with a QR code"></td>
  </tr>
  <tr>
    <td align="center"><sub>Full-screen live view</sub></td>
    <td align="center"><sub>Scan to link your account</sub></td>
  </tr>
</table>

## How it works

```mermaid
flowchart LR
    cam["Blink camera"] --> cloud["Blink cloud relay"]
    cloud -- "encrypted" --> bridge["Bridge<br>Docker, port 8099"]
    bridge -- "raw MPEG-TS, first choice" --> tv["Samsung TV app"]
    bridge -- "HLS, fallback" --> tv
    bridge -- "MP4 over WebSocket" --> web["Desktop browser"]
```

Blink cameras offer no local stream, so video always travels through Blink's servers, as it does in the phone app. The bridge signs in as you, opens the live view, and repackages it for the TV without re-encoding. That keeps the picture intact and the CPU load low.

More detail is on the [Architecture](https://github.com/REFFIXX/blink-tizen-security-dashboard/wiki/Architecture) page.

## Good to know

- **One live view at a time.** That is Blink's limit. Close the live view in the phone app if the TV shows no picture.
- **The first picture takes a few seconds** while the camera wakes up.
- **Sessions last about five minutes.** The app then opens a new one by itself. Leaving it running drains a battery camera.
- **Keep port 8099 inside your home.** Anyone who can open the pairing page can unlink the account. To lock it on a shared network, [set a token](https://github.com/REFFIXX/blink-tizen-security-dashboard/wiki/Security-and-privacy).

## Update

> **Using Docker Compose?** Follow [the Compose steps in the wiki](https://github.com/REFFIXX/blink-tizen-security-dashboard/wiki/Updating-and-backup#update-a-docker-compose-setup) instead. The commands below would make you link Blink again.

```bash
docker pull ghcr.io/reffixx/blink-tizen-security-dashboard:latest
```

```bash
docker rm -f blink-live
```

Then run the command from step 1 again. Your login is kept. When the [release notes](CHANGELOG.md) mention the TV app, install the new `BlinkLive.wgt` too.

<details>
<summary><b>Build it yourself</b></summary>

<br>

```bash
git clone https://github.com/REFFIXX/blink-tizen-security-dashboard.git
cd blink-tizen-security-dashboard
docker compose up -d --build
./scripts/bridge-url.sh
```

Copy `.env.example` to `.env` to change the port, time zone or token. `python3 scripts/build_wgt.py` builds the TV app to `dist/BlinkLive.wgt`.

To work on the TV app without a TV or a Blink account, run `./scripts/dev.sh` and open <http://127.0.0.1:8098/app/>. The [Development](https://github.com/REFFIXX/blink-tizen-security-dashboard/wiki/Development) page covers tests and releases.

</details>

## Credits

- [blinkpy](https://github.com/fronzbot/blinkpy) speaks Blink's API and live-view relay.
- [blink2video](https://github.com/nico579/blink2video) showed the live-view and ffmpeg approach.
- [blink-liveview-middleware](https://github.com/amattu2/blink-liveview-middleware) and [immi2mpeg](https://github.com/Wilkware/immi2mpeg) documented the protocol.
- [Apps2Samsung](https://github.com/Apps2Samsung/Apps2Samsung) gets the app onto the TV.
- The palette is Monokai Pro by Wimer Hazenberg.

[GPL-3.0](LICENSE), with third-party notices in [NOTICE.md](NOTICE.md). Not affiliated with Blink, Amazon, Samsung or Tizen.
