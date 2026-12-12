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
base=https://raw.githubusercontent.com/ssikssik/ssikssik-jetson/e594b6970b2f8d7cf1ea86438f302eac52e6704f
curl -fsSL --retry 3 $base/install-n16.sh -o $folder/install-n16.sh
echo 4e236c0fcfba8a98f040655cba2f8f8972f676e7af9ffa75cefb7fce0a6edf51 $folder/install-n16.sh | sha256sum -c -
curl -fsSL --retry 3 $base/model_setup.py -o $folder/model_setup.py
echo 7fe705ae66e131371bbd102ee169283614a5bc5d3de3e986f48db7cb4540b2f7 $folder/model_setup.py | sha256sum -c -
curl -fsSL --retry 3 $base/models.json -o $folder/models.json
echo 7ce1a3acd4bab19626dd0710b354f384974caf47244d006622ec8e9d107d34b4 $folder/models.json | sha256sum -c -
sudo python3 -I -X utf8 -u $folder/model_setup.py --parked --install-server
/opt/jetlink/current/bin/jetlink-server --version
systemctl is-active jetlink-server'
