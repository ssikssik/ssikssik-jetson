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
base=https://raw.githubusercontent.com/ssikssik/ssikssik-jetson/53b2f4f9dde3077b0588b1523a88efade66bdd0a
curl -fsSL --retry 3 $base/install-n16.sh -o $folder/install-n16.sh
echo 4c533277202c843fec6a1fb8383a224837abc46b270e66eaf7cd9b610290c7f6 $folder/install-n16.sh | sha256sum -c -
curl -fsSL --retry 3 $base/model_setup.py -o $folder/model_setup.py
echo 18ad944bc32d9b2c47bec2266f331137f88165173eefb5a905f148bfc3975957 $folder/model_setup.py | sha256sum -c -
curl -fsSL --retry 3 $base/models.json -o $folder/models.json
echo 460479850d56f731692e23c0f3361da748622375daf1eb8158f366a796bbb9ef $folder/models.json | sha256sum -c -
sudo python3 -I -X utf8 -u $folder/model_setup.py --parked --install-server
/opt/jetlink/current/bin/jetlink-server --version
systemctl is-active jetlink-server
'@
$remoteCommand = $remoteCommand -replace '\r?\n', '; '
& $ssh.Source -t -o ConnectTimeout=15 -p $Port $Jetson $remoteCommand
if ($LASTEXITCODE -ne 0) {
    throw "SSH 연결 또는 Jetlink 설치 확인에 실패했습니다. 종료 코드 $LASTEXITCODE"
}
