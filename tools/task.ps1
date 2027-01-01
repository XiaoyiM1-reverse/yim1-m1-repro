param(
    [Parameter(Position = 0, Mandatory = $true)]
    [ValidateSet('verify')]
    [string]$Action,
    [ValidateSet('docs')]
    [string]$Only = 'docs'
)

$repoRoot = Split-Path -Parent $PSScriptRoot
Push-Location $repoRoot
try {
    if ($Action -eq 'verify' -and $Only -eq 'docs') {
        & python tools/build_doc_tree.py --check
        if ($LASTEXITCODE -ne 0) {
            exit $LASTEXITCODE
        }
        & python tools/verify_docs.py
        exit $LASTEXITCODE
    }
} finally {
    Pop-Location
}
