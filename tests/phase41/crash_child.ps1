#requires -Version 5.1
param(
    [Parameter(Mandatory)][ValidateSet('after-rename', 'before-move')][string]$Stage,
    [Parameter(Mandatory)][string]$Common,
    [Parameter(Mandatory)][string]$From,
    [Parameter(Mandatory)][string]$To,
    [Parameter(Mandatory)][string]$TargetRoot,
    [Parameter(Mandatory)][string]$WorkDir
)

# Fixture-only crash simulator. No production switch exists: this script
# dot-sources the real helpers and replaces the single documented boundary
# helper so the process dies exactly at a crash window. Exit 42 = simulated
# abrupt termination (no cleanup code runs).
. $Common

if ($Stage -eq 'after-rename') {
    function Move-OabStagedFile([string]$src, [string]$dst) {
        if (Test-Path -LiteralPath $dst) { [IO.File]::Delete($dst) }
        [IO.File]::Move($src, $dst)
        exit 42
    }
}
else {
    function Move-OabStagedFile([string]$src, [string]$dst) { exit 42 }
}

$null = Replace-OabFileTransactional $From $To $TargetRoot $WorkDir
exit 0
