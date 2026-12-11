#!/usr/bin/env bash
# Turns a fresh Ubuntu 24.04 server into JobsMoat's own GitHub Actions runner, so the
# Workday reads go out from one address of our own instead of GitHub's shared ones.
# The crawler's rules do not change on it: robots.txt, pacing, and backing off on 429.
#
# Run once, as root, in the server's console:
#   curl -fsSL https://raw.githubusercontent.com/javanon86/jobsmoat/main/ops/setup-runner.sh | bash -s -- RUNNER_TOKEN
# RUNNER_TOKEN is the value after --token on GitHub's page:
#   repo Settings > Actions > Runners > New self-hosted runner (it expires after an hour).
set -euo pipefail

TOKEN="${1:?Pass the runner token from GitHub (Settings > Actions > Runners > New self-hosted runner)}"
REPO_URL="https://github.com/javanon86/jobsmoat"
RUNNER_DIR=/home/runner/actions-runner

export DEBIAN_FRONTEND=noninteractive
apt-get update -y
apt-get install -y curl jq git python3 python3-venv python3-pip unattended-upgrades

# 1 GB servers: add swap so a large Workday list never runs out of memory
if ! swapon --show | grep -q /swapfile; then
  fallocate -l 1G /swapfile
  chmod 600 /swapfile
  mkswap /swapfile
  swapon /swapfile
  echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

id runner >/dev/null 2>&1 || useradd -m -s /bin/bash runner

VER=$(curl -fsSL https://api.github.com/repos/actions/runner/releases/latest | jq -r .tag_name | sed 's/^v//')
mkdir -p "$RUNNER_DIR"
cd "$RUNNER_DIR"
curl -fsSL -o runner.tgz "https://github.com/actions/runner/releases/download/v${VER}/actions-runner-linux-x64-${VER}.tar.gz"
tar xzf runner.tgz
rm runner.tgz
chown -R runner:runner "$RUNNER_DIR"
./bin/installdependencies.sh

sudo -u runner ./config.sh --unattended --url "$REPO_URL" --token "$TOKEN" \
  --name jobsmoat-workday --labels workday --replace
./svc.sh install runner
./svc.sh start

echo
echo "Done. On GitHub (Settings > Actions > Runners), jobsmoat-workday should show Idle."
echo "This server's address: $(curl -fsSL https://api.ipify.org || echo unknown)"
