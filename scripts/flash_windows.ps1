# Compare a repacked boot.img or BOOT-only TAR offline. This script never contacts a phone.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$TarPath,
    [string]$StockPath = (Join-Path $PSScriptRoot '..\out\downloaded\SM-F926N-ReSukiSU-Odin-5.4.274-qgki\SM-F926N-Stock-Restore-Odin.tar'),
    [ValidateSet('stock', 'ksu')]
    [string]$Mode = 'stock',
    [switch]$DryRun,
    [switch]$SkipRebootToDownload
)
$ErrorActionPreference = 'Stop'
if (-not $DryRun) {
    throw 'This diagnostic workflow does not flash a phone. Add -DryRun for an offline comparison.'
}
# The PowerShell provider prefix on UNC paths is invalid for native Python.
$Candidate = (Resolve-Path -LiteralPath $TarPath).ProviderPath
$Reference = (Resolve-Path -LiteralPath $StockPath).ProviderPath
$Python = (Get-Command 'python.exe' -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
$Mode = $Mode.ToLowerInvariant()
$AuditMode = if ($Mode -eq 'stock') { 'control' } else { 'ksu' }
& $Python (Join-Path $PSScriptRoot 'audit_boot.py') --stock $Reference --candidate $Candidate --mode $AuditMode --repack
if ($LASTEXITCODE -ne 0) {
    throw 'The boot image failed the offline repack checks.'
}
& $Python (Join-Path $PSScriptRoot 'compare_q2q_crc.py') $Reference $Candidate --mode $Mode --all
if ($LASTEXITCODE -ne 0) {
    throw "The kernel exports failed the KYD9 $Mode ABI check."
}
Write-Output 'Offline comparison completed. No boot, signature or hardware test was performed.'
