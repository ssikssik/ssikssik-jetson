#!/usr/bin/env bash
# CI only: run the real installer and the real 0.9.7 USB receiver with systemd on
# a disposable ARM64 VM. The server binary is a stand-in, there is no GPU or USB.
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && $EUID == 0 ]] || { echo 'CI only' >&2; exit 1; }
here=$(cd "$(dirname "$0")" && pwd)
base=0.11.2-ssikssik-0.9
new=$base.8
releases=https://github.com/ssikssik/ssikssik-jetson/releases/download
old_installer=https://raw.githubusercontent.com/ssikssik/ssikssik-jetson/124f24d/install-n16.sh
root=/opt/jetlink
t=$(mktemp -d)
cd "$t"
cat > server.c <<'C'
#include <stdio.h>
#include <string.h>
#include <unistd.h>
int main(int n, char **a) {
  char path[4096], text[99] = "";
  if (n > 1 && !strcmp(a[1], "backends")) return puts("trt: usable: test") < 0;
  if (n > 1 && !strcmp(a[1], "--version")) {
    path[readlink("/proc/self/exe", path, 4000)] = 0;
    strcpy(strstr(path, "/bin/jetlink-server"), "/VERSION");
    return !fgets(text, 99, fopen(path, "r")) || fputs(text, stdout) < 0;
  }
  path[readlink("/proc/self/exe", path, 4000)] = 0;
  strcpy(strrchr(path, '/'), "/jetpack-7.2.2");
  if (!access(path, F_OK) && !access("/run/test-broken", F_OK)) return 1;
  for (;;) pause();
}
C
gcc -o server server.c
# Only the L4T package version is faked.
cat > /usr/local/bin/dpkg-query <<'S'
#!/bin/sh
case "$*" in *nvidia-l4t-core*) cat /run/test-l4t ;; *) exec /usr/bin/dpkg-query "$@" ;; esac
S
chmod 755 /usr/local/bin/dpkg-query
# The service waits for the data partition and the GPU. This VM has neither.
sed -i '\#[[:space:]]/mnt[[:space:]/]#d' /etc/fstab
touch /dev/nvidia0
systemctl daemon-reload
curl -fsSL "$old_installer" -o old.sh
cp "$here/install-n16.sh" new.sh

# pack <version> <flavor> <version to label it with> <installer> <key prefix>
pack() {
  local from="jetlink-server-$1-$2" to="jetlink-server-$3-$2"
  [[ -f $from.tar.gz ]] || curl -fsSL "$releases/v$1/$from.tar.gz" -o "$from.tar.gz"
  rm -rf unpack && mkdir -p unpack "files-$3"
  tar -xzf "$from.tar.gz" -C unpack
  [[ $from == "$to" ]] || mv "unpack/$from" "unpack/$to"
  echo "$3" > "unpack/$to/VERSION"
  cp server "unpack/$to/bin/jetlink-server"
  tar -czf "files-$3/$to.tar.gz" -C unpack "$to"
  (cd "files-$3" && sha256sum "$to.tar.gz" > "$to.tar.gz.sha256")
  sed -i "s/^readonly $5_sha256=.*/readonly $5_sha256=$(cut -d' ' -f1 "files-$3/$to.tar.gz.sha256")/" "$4"
}
pack $base.7 linux-aarch64 $base.7 old.sh next_prefix
pack $base.7a linux-aarch64-trt11 $base.7a old.sh trt11
pack $base.7 linux-aarch64 $new new.sh next_prefix
pack $base.7a linux-aarch64-trt11 $new new.sh trt11

jetpack() {
  echo "39.2.$1-20260101" > /run/test-l4t
  echo "# R39 (release), REVISION: 2.$1, GCID: 0, BOARD: generic" > /etc/nv_tegra_release
}
reset() {
  systemctl disable --now jetlink-server jetlink-usbc-awake 2>/dev/null || true
  rm -rf "$root" /etc/jetlink /etc/systemd/system/jetlink-server.service{,.d} /etc/udev/rules.d/99-jetlink-usb-wakeup.rules /run/test-broken
  systemctl daemon-reload
}
running() { readlink -f "/proc/$(systemctl show jetlink-server -p MainPID --value)/exe"; }
# expect <folder> <10|11>
expect() {
  [[ $(readlink "$root/current") == "$1" && $(running) == "$root/$1/bin/jetlink-server" ]]
  if [[ $2 == 11 ]]; then [[ -f $root/$1/bin/jetpack-7.2.2 ]]; else [[ ! -e $root/$1/bin/jetpack-7.2.2 ]]; fi
}
tidy() { [[ ! -e $root/$new-previous ]]; }
old_install() { bash old.sh --parked --offline "files-$1"; }
new_install() { bash "${1:-new.sh}" --parked --offline "files-$new"; }

# The comma's side of a USB update, against the receiver installed on the Jetson.
cat > usb.py <<'P'
import base64, pathlib, subprocess, sys
version, flavor, metadata = sys.argv[1:]
run = """import sys; sys.path.insert(0, '/opt/jetlink/current/bin')
import ssikssik_update as u
u.trusted_release = lambda trt11=False: u.parse_release(open(sys.argv[1]).read(), trt11)
u.main()"""
child = subprocess.Popen([sys.executable, "-c", run, metadata], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
def tell(line):
  child.stdin.write(line + "\n")
  child.stdin.flush()
tell("start " + version)
with open(f"files-{version}/jetlink-server-{version}-{flavor}.tar.gz", "rb") as data:
  for line in child.stdout:
    line = line.strip()
    if line == "next":
      tell("data " + base64.b64encode(data.read(65536)).decode())
    elif line == "verified":
      tell("apply " + version)
    else:
      break
sys.exit(line != "queued" or child.wait())
P
usb() {
  python3 usb.py "$new" "$1" new.sh
  for ((i = 0; i < 60; i++)); do
    systemctl is-active --quiet ssikssik-jetlink-update.service || break
    sleep 1
  done
  journalctl -u ssikssik-jetlink-update --no-pager -n 5
}

echo '== 0.9.7 over USB, then a JetPack upgrade'
reset; jetpack 1; old_install $base.7; expect $base.7 10
usb linux-aarch64; expect $new 10
new_install; expect $new 10
jetpack 2; new_install; expect $new 11; tidy
new_install; expect $new 11; tidy

echo '== 0.9.7a over USB'
reset; jetpack 2; old_install $base.7a; expect $base.7a 11
usb linux-aarch64-trt11; expect $new 11; tidy

echo '== JetPack upgraded from 0.9.7 straight to the new server'
reset; jetpack 1; old_install $base.7
jetpack 2; new_install; expect $new 11; tidy

echo '== a TensorRT 11 server that does not start'
reset; jetpack 1; new_install; expect $new 10
jetpack 2; touch /run/test-broken
if new_install; then exit 1; fi
expect "$new-previous" 10
if new_install; then exit 1; fi
expect "$new-previous" 10
rm /run/test-broken
new_install; expect $new 11; tidy

echo '== power loss at every step of the switch'
mapfile -t steps < <(awk '/^installed="\$root/ {on=1} on && /^ *(cp -a|rm -rf|mv -T|select_release|systemctl restart)/ {print NR} /^for \(\(attempt/ {exit}' new.sh)
(( ${#steps[@]} >= 7 ))
for line in "${steps[@]}"; do
  sed "${line}s/\$/; kill -9 \$\$/" new.sh > cut.sh
  reset; jetpack 1; new_install > /dev/null; jetpack 2
  code=0; new_install cut.sh > /dev/null 2>&1 || code=$?
  sed -n "${line}p" new.sh
  [[ $code == 137 ]]
  [[ $("$root/current/bin/jetlink-server" --version) == "$new" ]]
  systemctl restart jetlink-server; sleep 1
  [[ $(running) == "$(readlink -f "$root/current")/bin/jetlink-server" ]]
  new_install > /dev/null; expect $new 11; tidy
done

echo '== changed files of the same build stay refused'
echo '# local' >> $root/$new/bin/usb-install.sh
if new_install; then exit 1; fi
expect $new 11
grep -q '# local' $root/$new/bin/usb-install.sh
reset
echo 'SWITCH OK'
