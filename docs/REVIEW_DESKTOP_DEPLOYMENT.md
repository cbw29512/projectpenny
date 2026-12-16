# Penny Review desktop deployment

## Network path

The Windows desktop shortcut opens the local browser review UI through this private path:

    Windows desktop → SSH tunnel to NucBox → SSH tunnel to MacBookAI → review server

- MacBookAI review server: 127.0.0.1:8789 only.
- NucBox reverse-side listener: 127.0.0.1:18789 only.
- Windows local browser endpoint: 127.0.0.1:8789.
- No review web port is exposed to the LAN or internet. SSH is the only network transport.
- The Windows SSH client must connect non-interactively to spare@192.168.50.50.
- The NucBox SSH key must connect non-interactively to chriswilson@192.168.50.59.

## 1. MacBookAI — install the review server

Clone this branch if it is not already installed:

    mkdir -p "$HOME/Penny/Applications"
    git clone --branch feature/penny-originals-foundation https://github.com/cbw29512/projectpenny.git "$HOME/Penny/Applications/projectpenny"

Install the persistent LaunchAgent and create the review queue:

    cd "$HOME/Penny/Applications/projectpenny"
    bash deploy/macos/install_review_server.sh "$HOME/Penny/Deliverables/ReviewQueue"

The installer creates a random owner password and prints it once. Save it in a password manager. The configuration file is stored with mode 0600 at ~/Penny/Config/review-server.env. Do not put the password in Git, chat logs, or the desktop shortcut.

The service is designed to start with an empty queue and remain available while Penny produces the first review package.

Check the service:

    launchctl print "gui/$(id -u)/ai.penny.review-server"
    curl -fsS http://127.0.0.1:8789/health

The health endpoint requires authentication. A 401 response without credentials is expected and confirms the service is responding.

## 2. NucBox — install the SSH tunnel

Clone the same branch on the NucBox:

    mkdir -p "$HOME/Penny/Applications"
    git clone --branch feature/penny-originals-foundation https://github.com/cbw29512/projectpenny.git "$HOME/Penny/Applications/projectpenny"

Install the user service:

    cd "$HOME/Penny/Applications/projectpenny"
    bash deploy/nucbox/install_tunnel.sh

Check the tunnel:

    systemctl --user --no-pager --full status penny-review-tunnel.service
    ss -lnt | grep 18789

The tunnel listener must remain bound to 127.0.0.1. Do not change it to 0.0.0.0.

## 3. Windows desktop — install the icon

Clone the branch to a stable local path (Git for Windows and OpenSSH Client must be installed):

    $Root = Join-Path $env:LOCALAPPDATA "PennyReview\projectpenny"
    New-Item -ItemType Directory -Force -Path (Split-Path $Root) | Out-Null
    git clone --branch feature/penny-originals-foundation https://github.com/cbw29512/projectpenny.git $Root
    & "$Root\windows\Install-PennyReviewShortcut.ps1"

This creates Penny Review.lnk on the Windows desktop. Double-click it to establish the SSH tunnel and open the browser queue. The browser will request the owner password generated on MacBookAI.

The launcher writes connection diagnostics to %LOCALAPPDATA%\PennyReview\tunnel.log.

## 4. Production integration still required

The review UI, owner decision records and regeneration request file are not by themselves a complete production loop. The actual MacBookAI production worker must:

1. Call penny_originals.prepare_review.prepare after a completed render, passing the final MP4, real captions, queue root, unique job ID and title.
2. Monitor regeneration-request.json for QUEUED requests.
3. Verify the source video SHA-256 before using it.
4. Feed the recorded owner reason into the existing creative workflow; do not replace the existing renderer.
5. Produce a new unique review package. Never overwrite the previous review package or source assets.
6. Mark a request completed or failed with attempt count and error evidence. Never loop indefinitely.
7. Treat APPROVED as owner acceptance only. Publication remains a separate, manual owner action.

The production worker's actual command, input schema and source/output directories must be confirmed from the deployed MacBookAI pipeline before wiring this adapter. Do not invent a renderer command or mark this integration complete until an end-to-end render → review → regenerate → review test passes.

## Troubleshooting

- Browser cannot connect: verify the MacBook LaunchAgent, then the NucBox systemd tunnel, then the Windows SSH connection.
- SSH host-key errors: verify the host fingerprint out of band; do not disable strict host-key checking.
- Browser asks for credentials: use the owner password printed by the MacBook installer.
- Empty queue: expected until the first completed render is submitted through the production integration.
