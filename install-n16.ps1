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
base=https://raw.githubusercontent.com/ssikssik/ssikssik-jetson/2f8a7507733480204ac365b069fd87d1f3e7a1d3
curl -fsSL --retry 3 $base/install-n16.sh -o $folder/install-n16.sh
echo e66c1f1c6c8dfeaef88c6c2537384173d7126ab669af6c3b1ccf101091ba974e $folder/install-n16.sh | sha256sum -c -
curl -fsSL --retry 3 $base/model_setup.py -o $folder/model_setup.py
echo 44f226a9ba42a45d21682720e6a38b37a6c6a90f1038d0265f9489bd8b371f0d $folder/model_setup.py | sha256sum -c -
curl -fsSL --retry 3 $base/models.json -o $folder/models.json
echo bcf19891460c5fdc3bee239fead23c9f264715b978a27dde1080304c4d294fc4 $folder/models.json | sha256sum -c -
sudo python3 -I -X utf8 -u $folder/model_setup.py --parked --install-server
/opt/jetlink/current/bin/jetlink-server --version
systemctl is-active jetlink-server
'@
$remoteCommand = $remoteCommand -replace '\r?\n', '; '
& $ssh.Source -t -o ConnectTimeout=15 -p $Port $Jetson $remoteCommand
if ($LASTEXITCODE -ne 0) {
    throw "SSH 연결 또는 Jetlink 설치 확인에 실패했습니다. 종료 코드 $LASTEXITCODE"
}
