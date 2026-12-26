#!/usr/bin/env python3
"""Print the release notes for one version: its CHANGELOG section plus how to update."""

from __future__ import annotations

import re
import sys
from pathlib import Path

IMAGE = "ghcr.io/reffixx/blink-tizen-security-dashboard"
UPDATE = """
## Update the bridge

> **Using Docker Compose?** Follow [the Compose steps in the wiki](https://github.com/REFFIXX/blink-tizen-security-dashboard/wiki/Updating-and-backup#update-a-docker-compose-setup) instead. The commands below would make you link Blink again.

```bash
docker pull {image}:{tag}
docker rm -f blink-live
docker run -d --name blink-live --restart unless-stopped -p 8099:8099 -v blink-live-data:/data {image}:{tag}
```

The `blink-live-data` volume keeps the Blink login. If you set `BRIDGE_TOKEN` or other options, add them again. `:latest` points at this release.

## Update the TV app

Install `BlinkLive.wgt` with Apps2Samsung, which signs it for your TV. If the TV rejects the upgrade, uninstall the old app first and enter the bridge address again.
"""


def release_notes(tag: str, changelog: str) -> str:
    version = tag.removeprefix("v")
    match = re.search(
        rf"^## {re.escape(version)}\n(.*?)(?=^## |\Z)", changelog, re.MULTILINE | re.DOTALL
    )
    if match is None:
        raise SystemExit(f"CHANGELOG.md has no section for {version}")
    return match.group(1).strip() + "\n" + UPDATE.format(image=IMAGE, tag=tag)


if __name__ == "__main__":
    text = (Path(__file__).resolve().parent.parent / "CHANGELOG.md").read_text(encoding="utf-8")
    print(release_notes(sys.argv[1], text))
