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
base=https://raw.githubusercontent.com/ssikssik/ssikssik-jetson/53b2f4f9dde3077b0588b1523a88efade66bdd0a
curl -fsSL --retry 3 $base/install-n16.sh -o $folder/install-n16.sh
echo 4c533277202c843fec6a1fb8383a224837abc46b270e66eaf7cd9b610290c7f6 $folder/install-n16.sh | sha256sum -c -
curl -fsSL --retry 3 $base/model_setup.py -o $folder/model_setup.py
echo 18ad944bc32d9b2c47bec2266f331137f88165173eefb5a905f148bfc3975957 $folder/model_setup.py | sha256sum -c -
curl -fsSL --retry 3 $base/models.json -o $folder/models.json
echo 460479850d56f731692e23c0f3361da748622375daf1eb8158f366a796bbb9ef $folder/models.json | sha256sum -c -
sudo python3 -I -X utf8 -u $folder/model_setup.py --parked --install-server
/opt/jetlink/current/bin/jetlink-server --version
systemctl is-active jetlink-server'
