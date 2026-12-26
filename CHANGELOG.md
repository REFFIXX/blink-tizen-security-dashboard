# Changelog

## 1.1.3

Update the bridge **and** install the new `BlinkLive.wgt`.

- **Shorter TV buffer.** The app now asks for 1 second of video before it plays, then 2, then 4, and uses the first the TV accepts. It used to ask only for 2, which some TVs may refuse, because Samsung documents a minimum of 4.
- A camera that stutters twice within a minute on the 1-second buffer reopens with the longer one, and keeps it for a week.
- **Start-up timing.** The bridge log shows how long Blink, the first video, the first keyframe and the TV each took. `/api/doctor` shows the latest start as `last_start`.

## 1.1.2

Update the bridge **and** install the new `BlinkLive.wgt`. Both changed. Either one still works with 1.1.1 of the other.

### Fixed on the TV

- **Every camera is visible.** The home screen had two columns and no scrolling, so a third camera sat below the edge of the screen. Three or more cameras now use three columns, and rows scroll with the focus.
- **Audio channel 2 works.** The setting did nothing on the raw stream the TV tries first. Channel 2 now uses HLS, the only transport that can carry it.
- A short rebuffer no longer leaves the label on `BUFFERING` while the picture plays.
- A stream that stalls or never delivers a picture now reconnects or falls back to HLS. It used to wait forever.
- A camera that fails right after connecting stops after four tries. It used to be woken again and again.
- Opening a camera while the home screen refreshed could throw you back out of the live view.

### Fixed on the bridge

- **A reboot without internet no longer looks like a lost login.** The bridge keeps retrying the saved session until Blink answers.
- The new refresh token is saved even when the rest of the sign-in fails, so a hiccup at the wrong moment does not cost you the login.
- **Switching cameras quickly** goes straight to the last one. The bridge used to wake each camera you passed, one after another.
- A player that fell behind on the raw stream froze. It is now closed, and the app reconnects.
- A live view Blink refuses fails at once instead of after 45 seconds.
- The pairing page shows its logo again, and no longer says video is "never uploaded": Blink live views always pass through Blink's own servers.
- `BLINK_AUDIO=0` now also applies to the raw stream.

### Security

- Another website open in a browser on your network could unlink the Blink account or wake a camera by posting to the bridge. The bridge now refuses those requests. `BRIDGE_TOKEN` is still the way to keep other devices on the network out.

### New

- **Pair by QR code.** The "Link your Blink account" screen shows a code to scan with your phone.
- **Keys 1–9** open a camera directly. **CH+ / CH−** step through them.
- The TV remembers the last camera you watched.
- Cameras with a weak Wi-Fi signal say so.
- The Docker image also runs on **arm64**, such as a 64-bit Raspberry Pi.

### Faster

- Reopening a camera within 30 seconds starts on a keyframe the bridge already has, instead of waiting for the next one.
- The home screen redraws only when something changed, and unchanged thumbnails are not downloaded again.

## 1.1.1

- `/api/health` no longer publishes HLS and MPEG-TS session ids. Those ids are the stream URLs.

## 1.1.0

- First public release: Tizen TV app, Docker bridge, raw MPEG-TS, HLS and WebSocket live view.
