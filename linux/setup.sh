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

# 1. Find the .deb to install:
#    stable (the default) is the newest release not marked as a pre-release,
#    prerelease is the newest release of any kind,
#    GOBLIN_VERSION=v1.2.3 is that exact release (newer or older than the one installed).
CHANNEL="${GOBLIN_CHANNEL:-stable}"
VERSION="${GOBLIN_VERSION:-}"
CACHE_DIR="${GOBLIN_CACHE_DIR:-/var/cache/goblin-speaks}"
case "$CHANNEL" in
    stable)     RELEASES_URL="https://api.github.com/repos/$REPO/releases/latest" ;;
    prerelease) RELEASES_URL="https://api.github.com/repos/$REPO/releases" ;;
    *)
        echo "[!] Error: GOBLIN_CHANNEL must be 'stable' or 'prerelease', not '$CHANNEL'."
        exit 1
        ;;
esac

INSTALL_OPTS=""
DEB_FILE=""
if [ -n "$VERSION" ]; then
    if ! [[ "$VERSION" =~ ^v?[0-9][A-Za-z0-9._+~-]*$ ]]; then
        echo "[!] Error: GOBLIN_VERSION must look like v1.2.3, not '$VERSION'."
        exit 1
    fi
    case "$VERSION" in v*) ;; *) VERSION="v$VERSION" ;; esac
    RELEASES_URL="https://api.github.com/repos/$REPO/releases/tags/$VERSION"
    INSTALL_OPTS="--allow-downgrades"
    CACHED="$CACHE_DIR/goblin-speaks_${VERSION#v}_arm64.deb"
    if [ -f "$CACHED" ]; then
        echo "[+] Using the copy kept on this machine: $CACHED"
        DEB_FILE="$CACHED"
    fi
fi

if [ -z "$DEB_FILE" ]; then
    echo "[+] Fetching the release from GitHub (${VERSION:-$CHANNEL channel})..."
    DOWNLOAD_URL=$(curl -s "$RELEASES_URL" | grep "browser_download_url.*\.deb" | head -n 1 | cut -d '"' -f 4)

    if [ -z "$DOWNLOAD_URL" ]; then
        echo "[!] Error: Could not find a release to download (${VERSION:-$CHANNEL}). Check https://github.com/$REPO/releases"
        if [ -z "$VERSION" ] && [ "$CHANNEL" = "stable" ]; then
            echo "    No release may have been marked stable yet. To take the newest build instead, run with GOBLIN_CHANNEL=prerelease."
        fi
        exit 1
    fi

    echo "[+] Downloading: $DOWNLOAD_URL"
    WORK_DIR=$(mktemp -d)
    trap 'rm -rf "$WORK_DIR"' EXIT
    chmod 755 "$WORK_DIR"      # mktemp makes it private, and apt then warns that its own user cannot read the package
    DEB_FILE="$WORK_DIR/$(basename "$DOWNLOAD_URL")"
    if ! curl -fL -s -o "$DEB_FILE" "$DOWNLOAD_URL"; then
        echo "[!] Error: The download failed. Check the network and try again."
        exit 1
    fi
    echo "[✓] Download complete."

    # Keep the last three, so 'goblin-speaks update --previous' can go back without a network
    if mkdir -p "$CACHE_DIR" 2>/dev/null; then
        cp -f "$DEB_FILE" "$CACHE_DIR/" || true
        ls -t "$CACHE_DIR"/goblin-speaks_*.deb 2>/dev/null | tail -n +4 | xargs -r rm -f
        chown -R root:root "$CACHE_DIR" 2>/dev/null || true     # root's, so the goblin account cannot swap a package
        chmod 755 "$CACHE_DIR" 2>/dev/null || true
    fi
    DOWNLOADED=1
fi

# 2. Install the .deb — apt resolves dependencies (e.g. tmux) and postinst handles user/systemd setup
echo "[+] Installing package..."
apt install -y $INSTALL_OPTS "$DEB_FILE"

echo "=== Setup Complete! ==="
echo "Check the live application status with: systemctl status goblin.service"
echo "Attach to the application terminal with: sudo -u goblin tmux a"
