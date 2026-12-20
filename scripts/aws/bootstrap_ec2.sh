#!/usr/bin/env bash
# Bootstrap script for a single Ubuntu Server 24.04 LTS EC2 instance (ap-south-1).
# Do NOT run until AWS EC2 creation is explicitly approved.
set -euo pipefail

APP_DIR="/opt/frostlink"
DEPLOY_USER="${SUDO_USER:-ubuntu}"

echo "[1/5] Installing Docker Engine & Compose plugin..."
sudo apt-get update -y
sudo apt-get install -y --no-install-recommends ca-certificates curl git gnupg
sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
sudo chmod a+r /etc/apt/keyrings/docker.gpg
echo \
  "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu \
  $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | \
  sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt-get update -y
sudo apt-get install -y --no-install-recommends docker-ce docker-ce-cli containerd.io docker-compose-plugin
sudo usermod -aG docker "$DEPLOY_USER"

echo "[2/5] Configuring Docker daemon log rotation..."
sudo mkdir -p /etc/docker
sudo tee /etc/docker/daemon.json > /dev/null <<'EOF'
{
  "log-driver": "json-file",
  "log-opts": {
    "max-size": "10m",
    "max-file": "3"
  }
}
EOF
sudo systemctl enable --now docker
sudo systemctl restart docker

echo "[3/5] Preparing application directory at ${APP_DIR}..."
sudo mkdir -p "$APP_DIR"
sudo chown -R "$DEPLOY_USER":"$DEPLOY_USER" "$APP_DIR"
chmod 750 "$APP_DIR"

echo "[4/5] Preparing restricted .env placeholder location (no secrets written)..."
if [ ! -f "${APP_DIR}/.env" ]; then
  touch "${APP_DIR}/.env"
  chmod 600 "${APP_DIR}/.env"
fi

echo "[5/5] Bootstrap complete."
echo "Next manual steps:"
echo "  1. Log out/in so docker group membership applies."
echo "  2. Clone FrostLink into ${APP_DIR} and populate ${APP_DIR}/.env (chmod 600)."
echo "  3. Deploy a specific commit SHA via scripts/aws/deploy_staging.sh <COMMIT_SHA>."
