"""Build the single-use installer for the owner's existing R39.2.1 JetLink units."""
from pathlib import Path
import shlex

HERE = Path(__file__).resolve().parent
WATCH = '/etc/systemd/system/ssikssik-jetlink-usbc-resume.service'
AWAKE = '/etc/systemd/system/jetlink-usbc-awake.service'
GUARD = '/usr/local/sbin/jetlink-usbc-awake.py'
RESUME = '/usr/local/lib/ssikssik-jetlink/resume_usbc.py'


def build():
  source = (HERE.parent/'install-n16.sh').read_text().split('install_usbc_awake_guard() {', 1)[1]
  files = {
    GUARD: source.split("<<'PY'\n",1)[1].split('\nPY\n',1)[0]+'\n',
    AWAKE: source.split("<<'UNIT'\n",1)[1].split('\nUNIT\n',1)[0]+'\n',
    RESUME: (HERE/'resume_usbc.py').read_text(),
    WATCH: (HERE/Path(WATCH).name).read_text(),
  }
  write = ''
  for name, content in files.items():
    write += "printf %s "+shlex.quote(content)+' > "$work/'+Path(name).name+'"\n'
  return r'''set -euo pipefail
umask 077
[[ $EUID == 0 && $1 == --parked && $(date +%s) -le $2 ]]
sha256sum -c - <<'END'
a74dae14d20c0169e02c6a56f442db37315b252cdba130c3fb92ab63793dc607  /usr/local/lib/ssikssik-jetlink/resume_usbc.py
dd3ff8ff7d1b4123d9c18807f6d3be43368c3953bff768bc8186ec1d57a8e554  /etc/systemd/system/ssikssik-jetlink-usbc-resume.service
91b34858d067379d41c945672040ac9f9c4abb886bbe46873dfa85af904f04b8  /usr/local/sbin/jetlink-usbc-awake.py
4c34c4468f767340c1e5b613e91a363476dd8e591cbcab37a9ae5a3d679a4af5  /etc/systemd/system/jetlink-usbc-awake.service
END
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
''' + write + r'''
cd "$work"
python3 -IB -c 'import runpy,pathlib; assert runpy.run_path("resume_usbc.py")["supported"](pathlib.Path("/"))'
python3 -IB -c 'import runpy; runpy.run_path("jetlink-usbc-awake.py")'
watch=ssikssik-jetlink-usbc-resume.service
guard=jetlink-usbc-awake.service
files=(/usr/local/sbin/jetlink-usbc-awake.py /etc/systemd/system/$guard /usr/local/lib/ssikssik-jetlink/resume_usbc.py /etc/systemd/system/$watch)
backup=$(mktemp -d /var/backups/jetlink-usbc.XXXXXXXX)
echo "백업 경로 $backup"
for path in "${files[@]}"; do cp -p "$path" "$backup/"; done
restore() {
  trap - ERR
  set +e
  systemctl disable --now "$watch"
  for path in "${files[@]}"; do cp -p "$backup/${path##*/}" "$path"; done
  systemctl daemon-reload
  systemctl enable "$watch"
  systemctl restart "$guard"
  echo '복원 결과 점검 필요'
  exit 1
}
trap restore ERR
systemctl disable --now "$watch"
for path in "${files[@]}"; do
  mode=0644
  if [[ $path == /usr/local/sbin/* ]]; then mode=0755; fi
  install -m "$mode" "${path##*/}" "$path"
done
systemctl daemon-reload
systemctl enable "$watch"
systemctl restart "$guard" "$watch"
sleep 3
for unit in "$guard" "$watch"; do systemctl is-active --quiet "$unit"; systemctl is-enabled --quiet "$unit"; done
for path in "${files[@]}"; do cmp "${path##*/}" "$path"; done
trap - ERR
echo '설치 및 서비스 실행 확인'
'''
