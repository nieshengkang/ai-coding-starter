[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Name,
    [Parameter(Mandatory)][string]$Target,
    [Parameter(Mandatory)][ValidateSet('lite','full')][string]$Mode,
    [Parameter(Mandatory)][ValidateSet('mobile','desktop','admin-web','web','backend')][string[]]$Platform,
    [string]$Goal,
    [string]$Backend,
    [string]$Frontend,
    [string]$Storage,
    [string]$Owner,
    [switch]$BrandIP,
    [switch]$Motion,
    [switch]$NoCanvas,
    [ValidateSet('classic','cockpit')][string]$CanvasTemplate
)
$ErrorActionPreference = 'Stop'
$tool = Join-Path $PSScriptRoot 'bootstrap.py'
$cli = @('--target', $Target, '--name', $Name, '--mode', $Mode, '--platform')
$cli += @($Platform | ForEach-Object { $_.ToLowerInvariant() })
foreach ($item in @('Goal','Backend','Frontend','Storage','Owner')) {
    if ($PSBoundParameters.ContainsKey($item)) {
        $cli += @(('--' + $item.ToLowerInvariant()), $PSBoundParameters[$item])
    }
}
if ($BrandIP) { $cli += '--brand-ip' }
if ($Motion) { $cli += '--motion' }
if ($PSBoundParameters.ContainsKey('CanvasTemplate')) {
    $cli += @('--canvas-template', $CanvasTemplate.ToLowerInvariant())
}
if ($NoCanvas) { $cli += '--no-canvas' }
& python -I -B -X utf8 $tool @cli
if ($LASTEXITCODE -ne 0) { throw "Project initialization failed ($LASTEXITCODE)." }
