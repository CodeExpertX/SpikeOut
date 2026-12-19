<#
.SYNOPSIS
  Sign the SpikeOut MSI with Authenticode and prove the signature verifies.

.DESCRIPTION
  SmartScreen blocks an unsigned installer until it has enough reputation. This
  script signs the built MSI with a code-signing certificate (a .pfx), using
  SHA-256 and an RFC 3161 timestamp so the signature stays valid after the
  certificate expires, then verifies it the way Windows will (`signtool verify
  /pa`: the "all policies" check SmartScreen and the installer use).

  The certificate password arrives in WINDOWS_CERT_PASSWORD and the file as
  base64 in WINDOWS_CERT_P12 (a GitHub secret cannot hold a binary). Both or
  neither: release.yml refuses a half-configured environment, because shipping
  a silently unsigned installer is worse than shipping none.

  The .pfx is written to the runner's temp folder, used, and removed in a
  finally block, so a failed step does not leave a private key behind.

.PARAMETER Msi
  The MSI to sign, in place.

.PARAMETER PfxPath
  A .pfx file to use (already on disk). Ignored when -PfxBase64 is given.

.PARAMETER PfxBase64
  The .pfx, base64-encoded (the form WINDOWS_CERT_P12 takes in the workflow).

.PARAMETER Password
  The .pfx password.

.PARAMETER TimestampUrl
  RFC 3161 timestamp authority. Default: DigiCert's.

.EXAMPLE
  pwsh clients/windows/packaging/sign-msi.ps1 -Msi out/SpikeOut-0.3.0-x64.msi `
    -PfxBase64 $env:WINDOWS_CERT_P12 -Password $env:WINDOWS_CERT_PASSWORD
#>
param(
  [Parameter(Mandatory = $true)] [string] $Msi,
  [string] $PfxPath = "",
  [string] $PfxBase64 = "",
  [Parameter(Mandatory = $true)] [string] $Password,
  [string] $TimestampUrl = "http://timestamp.digicert.com",
  [string] $Description = "SpikeOut"
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

function Find-SignTool {
  $onPath = Get-Command signtool.exe -ErrorAction SilentlyContinue
  if ($onPath) { return $onPath.Source }
  $roots = @(
    (Join-Path ${env:ProgramFiles(x86)} "Windows Kits\10\bin"),
    (Join-Path $env:ProgramFiles "Windows Kits\10\bin")
  )
  foreach ($root in $roots) {
    if (-not (Test-Path -LiteralPath $root)) { continue }
    $found = Get-ChildItem -LiteralPath $root -Recurse -Filter "signtool.exe" -ErrorAction SilentlyContinue |
      Where-Object { $_.FullName -match '\\x64\\signtool\.exe$' } |
      Sort-Object FullName -Descending | Select-Object -First 1
    if ($found) { return $found.FullName }
  }
  throw "signtool.exe was not found: install the Windows SDK, or run this on a Windows runner"
}

$MsiPath = (Resolve-Path -LiteralPath $Msi).Path
$SignTool = Find-SignTool
$TempPfx = $null
$OwnsPfx = $false

try {
  if ($PfxBase64) {
    $TempPfx = Join-Path ([IO.Path]::GetTempPath()) ("spikeout-" + [guid]::NewGuid().ToString("N") + ".pfx")
    [IO.File]::WriteAllBytes($TempPfx, [Convert]::FromBase64String($PfxBase64))
    $Pfx = $TempPfx
    $OwnsPfx = $true
  } elseif ($PfxPath) {
    $Pfx = (Resolve-Path -LiteralPath $PfxPath).Path
  } else {
    throw "no certificate: pass -PfxBase64 or -PfxPath"
  }

  Write-Host "signing $MsiPath"
  & $SignTool sign /fd sha256 /f "$Pfx" /p "$Password" /tr "$TimestampUrl" /td sha256 /d "$Description" "$MsiPath"
  if ($LASTEXITCODE -ne 0) { throw "signtool sign failed with exit code $LASTEXITCODE" }

  # /pa: the check Windows itself makes. A signature that only passes /a is
  # not trusted by SmartScreen, so a weak chain must fail here, not at a user.
  & $SignTool verify /pa /v "$MsiPath"
  if ($LASTEXITCODE -ne 0) { throw "the MSI's signature does not verify (/pa): exit $LASTEXITCODE" }

  $sig = Get-AuthenticodeSignature -LiteralPath $MsiPath
  if ($sig.Status -ne "Valid") { throw "Authenticode status is $($sig.Status): $($sig.StatusMessage)" }
  Write-Host "signed: $($sig.SignerCertificate.Subject)"
  Write-Host "timestamp: $($sig.TimeStamperCertificate.Subject)"
} finally {
  if ($OwnsPfx -and $TempPfx -and (Test-Path -LiteralPath $TempPfx)) {
    # Overwrite before removing: a temp file on a shared runner is not a key store.
    try {
      $len = (Get-Item -LiteralPath $TempPfx).Length
      [IO.File]::WriteAllBytes($TempPfx, (New-Object byte[] $len))
    } catch {
      Write-Warning "could not zero the temporary .pfx: $($_.Exception.Message)"
    }
    Remove-Item -LiteralPath $TempPfx -Force
  }
}
