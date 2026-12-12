#Requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [ValidatePattern('^[a-zA-Z0-9_][a-zA-Z0-9_.-]*@[a-zA-Z0-9][a-zA-Z0-9.-]*$')]
    [string]$Jetson,

    [ValidateRange(1, 65535)]
    [int]$Port = 22,

    [switch]$Parked
)

$ErrorActionPreference = 'Stop'
if (-not $Parked) {
    throw '정차 상태에서 -Parked 옵션을 지정하세요. 설치 중 Jetlink가 재시작됩니다.'
}

$ssh = Get-Command ssh.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $ssh) {
    throw 'Windows 선택적 기능에서 OpenSSH 클라이언트를 설치하세요.'
}

# Keep sudo interactive. Only the Jetson downloads and runs the ARM64 installer.
$remoteCommand = @'
set -e
folder=$(mktemp -d /tmp/ssikssik-n16.XXXXXXXX)
trap 'rm -rf -- $folder' EXIT
base=https://raw.githubusercontent.com/ssikssik/ssikssik-jetson/e594b6970b2f8d7cf1ea86438f302eac52e6704f
curl -fsSL --retry 3 $base/install-n16.sh -o $folder/install-n16.sh
echo 4e236c0fcfba8a98f040655cba2f8f8972f676e7af9ffa75cefb7fce0a6edf51 $folder/install-n16.sh | sha256sum -c -
curl -fsSL --retry 3 $base/model_setup.py -o $folder/model_setup.py
echo 7fe705ae66e131371bbd102ee169283614a5bc5d3de3e986f48db7cb4540b2f7 $folder/model_setup.py | sha256sum -c -
curl -fsSL --retry 3 $base/models.json -o $folder/models.json
echo 7ce1a3acd4bab19626dd0710b354f384974caf47244d006622ec8e9d107d34b4 $folder/models.json | sha256sum -c -
sudo python3 -I -X utf8 -u $folder/model_setup.py --parked --install-server
/opt/jetlink/current/bin/jetlink-server --version
systemctl is-active jetlink-server
'@
$remoteCommand = $remoteCommand -replace '\r?\n', '; '
& $ssh.Source -t -o ConnectTimeout=15 -p $Port $Jetson $remoteCommand
if ($LASTEXITCODE -ne 0) {
    throw "SSH 연결 또는 Jetlink 설치 확인에 실패했습니다. 종료 코드 $LASTEXITCODE"
}
