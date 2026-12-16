# Penny Review desktop access

## Intended connection path

Windows desktop -> SSH tunnel to NucBox -> SSH tunnel to MacBookAI -> review server bound to MacBook loopback.

No review service is exposed directly to the LAN. Browser Basic authentication travels inside the SSH tunnels.

## Components

- PennyReview.ps1: launches the Windows-to-NucBox SSH tunnel and opens the browser.
- Install-PennyReview.ps1: installs the Penny Review desktop shortcut.
- deploy/nucbox/penny-review-tunnel.service: persistent NucBox-to-MacBook tunnel.
- deploy/macos/run_review_server.sh: headless MacBook service wrapper.
- deploy/macos/install_review_server.sh: installs the MacBook launch agent for a specific review package.

## Prerequisites before the shortcut can work

1. MacBookAI has a real review package directory containing a valid review.json and every asset named in it.
2. The review server is installed on MacBookAI and listens only on 127.0.0.1:8789.
3. The NucBox user tunnel service is installed and connected using ~/.ssh/penny_macbook_ed25519.
4. Windows OpenSSH can authenticate to spare@192.168.50.50 using a key or ssh-agent. The desktop launcher deliberately uses BatchMode=yes so it cannot hang on a hidden password prompt.

## Install the Windows shortcut

Extract the repository ZIP. Double-click Install-PennyReview.cmd in this folder. It copies the launcher into %LOCALAPPDATA%\PennyReview and creates a Penny Review shortcut on the desktop.

Double-clicking the shortcut starts/reuses the SSH tunnel and opens http://127.0.0.1:8789/. The browser prompts for HTTP Basic credentials. The username is owner; the password is the PENNY_REVIEW_TOKEN generated on MacBookAI during server installation.

## Current limitation

The current server serves one review package directory. Production still needs to create and populate review packages automatically from completed Penny renders and enqueue regeneration requests into the real renderer. Do not install the persistent MacBook service against an arbitrary deliverables directory or a test fixture.
