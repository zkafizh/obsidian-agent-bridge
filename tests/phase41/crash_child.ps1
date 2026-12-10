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

try {
    $null = Replace-OabFileTransactional $From $To $TargetRoot $WorkDir
}
catch {
    # Fixture diagnostic: pinpoint path-validation failures in CI logs
    # (compact: one line so it survives the test's stderr tail window).
    $parts = foreach ($p in @($From, $To, $TargetRoot, $WorkDir)) {
        $full = try { [IO.Path]::GetFullPath($p) } catch { 'ERR' }
        '{0}|eq={1}|re={2}' -f $p, ($full -eq $p), ($p -match '^[A-Za-z]:\\')
    }
    [Console]::Error.WriteLine('CRASH-ARGS ' + ($parts -join ' ;; '))
    throw
}
exit 0
