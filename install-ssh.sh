#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 2 || $1 != --parked || ! $2 =~ ^[a-zA-Z0-9_][a-zA-Z0-9_.-]*@[a-zA-Z0-9][a-zA-Z0-9.-]*$ ]]; then
  echo '정차 후 bash install-ssh.sh --parked user@jetson-host 형식으로 실행하세요.' >&2
  exit 1
fi

# Allocate a terminal so SSH and sudo use their own password prompts.
ssh -t -o ConnectTimeout=15 "$2" 'set -e
installer=$(mktemp /tmp/ssikssik-n16.XXXXXXXX)
trap "rm -f -- $installer" EXIT
curl -fsSL --retry 3 https://raw.githubusercontent.com/ssikssik/ssikssik-jetson/0c2b067da921b12710482daa82ff686151ffd2e7/install-n16.sh -o "$installer"
echo e4b45b3e32ac956a5c95fe5e43850cfa06de6422460362c8ae55c41af7a83213 "$installer" | sha256sum -c -
sudo bash "$installer" --parked
/opt/jetlink/current/bin/jetlink-server --version
systemctl is-active jetlink-server'
