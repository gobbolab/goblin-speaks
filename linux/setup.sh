#!/bin/bash

# Exit immediately if a command exits with a non-zero status
set -e 

# 0. Root Check
if [ "$EUID" -ne 0 ]; then
  echo "Error: Please run this setup script as root (use sudo)."
  exit 1
fi

REPO="gobbolab/goblin-speaks"

echo "=== Starting Goblin Speaks Setup ==="

# 1. Fetch the latest .deb download URL for the chosen channel:
#    stable (the default) is the newest release not marked as a pre-release,
#    prerelease is the newest release of any kind.
CHANNEL="${GOBLIN_CHANNEL:-stable}"
case "$CHANNEL" in
    stable)     RELEASES_URL="https://api.github.com/repos/$REPO/releases/latest" ;;
    prerelease) RELEASES_URL="https://api.github.com/repos/$REPO/releases" ;;
    *)
        echo "[!] Error: GOBLIN_CHANNEL must be 'stable' or 'prerelease', not '$CHANNEL'."
        exit 1
        ;;
esac

echo "[+] Fetching the newest release from GitHub ($CHANNEL channel)..."
DOWNLOAD_URL=$(curl -s "$RELEASES_URL" | grep "browser_download_url.*\.deb" | head -n 1 | cut -d '"' -f 4)

if [ -z "$DOWNLOAD_URL" ]; then
    echo "[!] Error: Could not find a $CHANNEL release to download. Check https://github.com/$REPO/releases"
    if [ "$CHANNEL" = "stable" ]; then
        echo "    No release may have been marked stable yet. To take the newest build instead, run with GOBLIN_CHANNEL=prerelease."
    fi
    exit 1
fi

echo "[+] Downloading: $DOWNLOAD_URL"
DEB_FILE="/tmp/goblin-speaks.deb"
curl -L -s -o "$DEB_FILE" "$DOWNLOAD_URL"
echo "[✓] Download complete."

# 2. Install the .deb — apt resolves dependencies (e.g. tmux) and postinst handles user/systemd setup
echo "[+] Installing package..."
apt install -y "$DEB_FILE"
rm -f "$DEB_FILE"

echo "=== Setup Complete! ==="
echo "Check the live application status with: systemctl status goblin.service"
echo "Attach to the application terminal with: sudo -u goblin tmux a"