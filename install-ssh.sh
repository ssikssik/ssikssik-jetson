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
base=https://raw.githubusercontent.com/ssikssik/ssikssik-jetson/2f8a7507733480204ac365b069fd87d1f3e7a1d3
curl -fsSL --retry 3 $base/install-n16.sh -o $folder/install-n16.sh
echo e66c1f1c6c8dfeaef88c6c2537384173d7126ab669af6c3b1ccf101091ba974e $folder/install-n16.sh | sha256sum -c -
curl -fsSL --retry 3 $base/model_setup.py -o $folder/model_setup.py
echo 44f226a9ba42a45d21682720e6a38b37a6c6a90f1038d0265f9489bd8b371f0d $folder/model_setup.py | sha256sum -c -
curl -fsSL --retry 3 $base/models.json -o $folder/models.json
echo bcf19891460c5fdc3bee239fead23c9f264715b978a27dde1080304c4d294fc4 $folder/models.json | sha256sum -c -
sudo python3 -I -X utf8 -u $folder/model_setup.py --parked --install-server
/opt/jetlink/current/bin/jetlink-server --version
systemctl is-active jetlink-server'
