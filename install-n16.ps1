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
base=https://raw.githubusercontent.com/ssikssik/ssikssik-jetson/1cf4998753b24ddcc60772da0406cc61b77830e2
curl -fsSL --retry 3 $base/install-n16.sh -o $folder/install-n16.sh
echo fdc3924c6a41e14b6bb4d1a5de089c3b59a87e2deeb8bc2ddb3f4685be297b8c $folder/install-n16.sh | sha256sum -c -
curl -fsSL --retry 3 $base/model_setup.py -o $folder/model_setup.py
echo 18ad944bc32d9b2c47bec2266f331137f88165173eefb5a905f148bfc3975957 $folder/model_setup.py | sha256sum -c -
curl -fsSL --retry 3 $base/models.json -o $folder/models.json
echo d3c85ce6662af2e7a259840af59f1f5e02245de1d0e53d3d31e56e84a3439d20 $folder/models.json | sha256sum -c -
sudo python3 -I -X utf8 -u $folder/model_setup.py --parked --install-server
/opt/jetlink/current/bin/jetlink-server --version
systemctl is-active jetlink-server
'@
$remoteCommand = $remoteCommand -replace '\r?\n', '; '
& $ssh.Source -t -o ConnectTimeout=15 -p $Port $Jetson $remoteCommand
if ($LASTEXITCODE -ne 0) {
    throw "SSH 연결 또는 Jetlink 설치 확인에 실패했습니다. 종료 코드 $LASTEXITCODE"
}
