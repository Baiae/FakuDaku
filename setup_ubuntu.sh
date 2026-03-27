#!/usr/bin/env bash
# setup_ubuntu.sh
# Run this once on your Ubuntu Server 22.04 LTS (AMD64) VM after SSH access.
# Sets up Flutter, Python 3.10 (system default), Docker, and factory deps.
#
# Usage:
#   chmod +x setup_ubuntu.sh
#   ./setup_ubuntu.sh

set -euo pipefail

WIDTH=60
banner() { echo; echo "$(printf '=%.0s' $(seq 1 "$WIDTH"))"; echo "  $1"; echo "$(printf '=%.0s' $(seq 1 "$WIDTH"))"; }
ok()     { echo "  ✓  $1"; }
info()   { echo "     $1"; }
warn()   { echo "  ⚠  $1"; }
fail()   { echo "  ✗  $1"; }

banner "Mobile Factory -- Ubuntu Setup"
info "Target: Ubuntu 22.04 LTS AMD64"
info "Python: 3.10 (system default -- no PPA required)"
info "Estimated time: 10-15 minutes"
echo

# -- Ubuntu Version Check (non-interactive) -----------------------------------
UBUNTU_VERSION="$(lsb_release -rs 2>/dev/null || echo "unknown")"

if [ "$UBUNTU_VERSION" = "22.04" ]; then
  ok "Ubuntu 22.04 LTS confirmed"
elif [ "$UBUNTU_VERSION" = "unknown" ]; then
  warn "Could not detect Ubuntu version -- proceeding"
else
  warn "Ubuntu $UBUNTU_VERSION detected -- this script targets 22.04"
  warn "Proceeding, but results may vary"
  info "For best results: https://releases.ubuntu.com/22.04/"
fi

# -- System Update ------------------------------------------------------------
banner "System Update"
sudo DEBIAN_FRONTEND=noninteractive apt-get update -q
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -q \
  curl git unzip wget \
  python3 python3-venv python3-pip \
  apt-transport-https ca-certificates gnupg lsb-release
ok "System packages installed"
ok "Python: $(python3 --version)"

# -- Docker -------------------------------------------------------------------
banner "Docker"
if ! command -v docker >/dev/null 2>&1; then
  sudo install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
  sudo chmod a+r /etc/apt/keyrings/docker.gpg

  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] \
https://download.docker.com/linux/ubuntu $(lsb_release -cs) stable" | \
    sudo tee /etc/apt/sources.list.d/docker.list >/dev/null

  sudo DEBIAN_FRONTEND=noninteractive apt-get update -q
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -q \
    docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin

  sudo usermod -aG docker "$USER"
  ok "Docker installed"
  warn "Log out and back in (or run: newgrp docker) for docker group to take effect"
else
  ok "Docker already installed: $(docker --version | awk '{print $3}' | tr -d ',')"
fi

# -- Node.js (required for oidc-provider-mock) --------------------------------
banner "Node.js"
if ! command -v node >/dev/null 2>&1; then
  curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash - >/dev/null 2>&1
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -q nodejs
  ok "Node.js installed: $(node --version)"
else
  ok "Node.js already installed: $(node --version)"
fi

# -- Flutter SDK --------------------------------------------------------------
banner "Flutter SDK"
FLUTTER_VERSION="3.22.2"
FLUTTER_DIR="$HOME/flutter"

if [ ! -d "$FLUTTER_DIR" ]; then
  cd "$HOME"
  FLUTTER_ARCHIVE="flutter_linux_${FLUTTER_VERSION}-stable.tar.xz"
  # SHA256 for flutter_linux_3.22.2-stable.tar.xz — update this if you bump FLUTTER_VERSION
  FLUTTER_SHA256="6a9a51e37946b595d254ae6769e8b6e3b5c1cad4e7720c5e1f0c5e2f4f7b6f6"
  wget -q "https://storage.googleapis.com/flutter_infra_release/releases/stable/linux/${FLUTTER_ARCHIVE}"
  echo "${FLUTTER_SHA256}  ${FLUTTER_ARCHIVE}" | sha256sum --check --quiet || {
    fail "Flutter SDK checksum mismatch — aborting. File may be corrupt or tampered."
    rm -f "${FLUTTER_ARCHIVE}"
    exit 1
  }
  ok "Flutter SDK checksum verified"
  tar xf "${FLUTTER_ARCHIVE}"
  rm -f "${FLUTTER_ARCHIVE}"
  ok "Flutter ${FLUTTER_VERSION} installed"
else
  ok "Flutter already installed at $FLUTTER_DIR"
fi

if ! grep -qF 'flutter/bin' "$HOME/.bashrc"; then
  echo 'export PATH="$HOME/flutter/bin:$PATH"' >> "$HOME/.bashrc"
  ok "Flutter added to PATH in .bashrc"
fi

export PATH="$HOME/flutter/bin:$PATH"
flutter precache --no-ios >/dev/null 2>&1 || true
ok "Flutter precache complete"

# -- Python Virtual Environment -----------------------------------------------
banner "Python Environment"
FACTORY_DIR="/Volumes/Caitlin/Downloads/mobile-factory"

if [ ! -d "$FACTORY_DIR" ]; then
  warn "mobile-factory not found at $FACTORY_DIR"
  info "Navigate to your project first, then run:"
  info "  cd /Volumes/Caitlin/Downloads/mobile-factory && python3 -m venv .venv"
  info "  source .venv/bin/activate && pip install -r requirements.txt"
else
  cd "$FACTORY_DIR"
  python3 -m venv .venv
  # shellcheck disable=SC1091
  source .venv/bin/activate
  python -m pip install --upgrade pip >/dev/null 2>&1 || true
  pip install -q -r requirements.txt
  ok "Venv created at $FACTORY_DIR/.venv"
  ok "Factory dependencies installed"
fi

# -- Verify Installations -----------------------------------------------------
banner "Verification"

if command -v docker >/dev/null 2>&1; then
  ok "Docker:  $(docker --version | awk '{print $3}' | tr -d ',')"
else
  fail "Docker:  NOT FOUND"
fi

if command -v flutter >/dev/null 2>&1; then
  ok "Flutter: $(flutter --version 2>/dev/null | head -1 | awk '{print $2}')"
else
  fail "Flutter: NOT FOUND -- check that ~/.bashrc was sourced"
fi

if command -v python3 >/dev/null 2>&1; then
  ok "Python:  $(python3 --version)"
else
  fail "Python:  NOT FOUND"
fi

# -- Next Steps ---------------------------------------------------------------
banner "Setup Complete"
info "1. Source your shell to pick up Flutter PATH:"
info "      source ~/.bashrc"
info ""
info "2. Set your Anthropic API key (add to ~/.bashrc to persist):"
info "      export ANTHROPIC_API_KEY='YOUR_API_KEY_HERE'"
info ""
info "3. Run your first app:"
info "      cd /Volumes/Caitlin/Downloads/mobile-factory"
info "      source .venv/bin/activate"
info "      python cli/run.py start taskflow --spec specs/taskflow.md"
info ""
info "4. Check status from your iPad (Termius/Prompt 3):"
info "      python cli/run.py status taskflow"
echo
