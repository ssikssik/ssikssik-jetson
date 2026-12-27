#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 2 || $1 != --parked || ! $2 =~ ^[a-zA-Z0-9_][a-zA-Z0-9_.-]*@[a-zA-Z0-9][a-zA-Z0-9.-]*$ ]]; then
  echo '정차 후 bash install-ssh.sh --parked user@jetson-host 형식으로 실행하세요.' >&2
  exit 1
fi

# Allocate a terminal so SSH and sudo use their own password prompts.
ssh -t -o ConnectTimeout=15 "$2" 'set -e
folder=$(mktemp -d /tmp/ssikssik-n16.XXXXXXXX)
trap "rm -rf -- $folder" EXIT
base=https://raw.githubusercontent.com/ssikssik/ssikssik-jetson/8d9cfaa4ea174f14abcbc0d6813724ff1e9657bc
curl -fsSL --retry 3 $base/install-n16.sh -o $folder/install-n16.sh
echo 17db99bd3b9514affad6bf34a56e9358d380da058c35ec04556e41fd778eac50 $folder/install-n16.sh | sha256sum -c -
curl -fsSL --retry 3 $base/model_setup.py -o $folder/model_setup.py
echo 18ad944bc32d9b2c47bec2266f331137f88165173eefb5a905f148bfc3975957 $folder/model_setup.py | sha256sum -c -
curl -fsSL --retry 3 $base/models.json -o $folder/models.json
echo d3c85ce6662af2e7a259840af59f1f5e02245de1d0e53d3d31e56e84a3439d20 $folder/models.json | sha256sum -c -
sudo python3 -I -X utf8 -u $folder/model_setup.py --parked --install-server
/opt/jetlink/current/bin/jetlink-server --version
systemctl is-active jetlink-server'
