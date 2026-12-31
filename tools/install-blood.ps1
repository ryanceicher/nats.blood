# Install the Windows x64 release into a new directory without changing PATH.
[CmdletBinding()]
param([Parameter(Mandatory, Position=0)][string] $Destination)

$ErrorActionPreference = 'Stop'
$version = '0.0.28'
$sha256 = '096ab95093b94792736121437f43f5eed7a240d14030196c126db79dd1f6aa0b'
$name = "blood-$version-windows-x86_64.zip"

if (Test-Path -LiteralPath $Destination) {
    throw "Choose a new directory. $Destination already exists."
}
$temp = $null
try {
    $archive = $env:BLOOD_ARCHIVE
    if (-not $archive) {
        $temp = New-TemporaryFile
        $archive = $temp.FullName
        Invoke-WebRequest "https://github.com/anomalyco/blood/releases/download/v$version/$name" -OutFile $archive
    }
    if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ne $sha256) {
        throw "SHA-256 mismatch for $name"
    }
    $output = New-Item -ItemType Directory -Path $Destination
    Expand-Archive -LiteralPath $archive -DestinationPath $output.FullName
    Write-Host "Installed Blood $version in $($output.FullName)"
} finally {
    if ($temp) { Remove-Item -LiteralPath $temp.FullName }
}
