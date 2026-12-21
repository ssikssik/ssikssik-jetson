#!/bin/bash
# The USB provisioner keeps a parked lease for the lifetime of this process.
set -eu
[[ $EUID == 0 && $# == 1 && $1 == --parked ]] || exit 1
cd -- "$(dirname -- "$0")"
exec /usr/bin/python3 -I -B -u ./auto_helper.py --parked
