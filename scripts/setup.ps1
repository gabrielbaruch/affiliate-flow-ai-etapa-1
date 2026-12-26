# Cria o .env com senhas aleatorias. Nao sobrescreve um .env existente.
# Texto sem acentos de proposito: o Windows PowerShell 5.1 le este arquivo como ANSI.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$example = Join-Path $root '.env.example'
$target = Join-Path $root '.env'

if (Test-Path $target) {
    Write-Host 'O arquivo .env ja existe; nada foi alterado.'
    exit 0
}

function New-Secret {
    $bytes = New-Object byte[] 32
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
    return ([System.BitConverter]::ToString($bytes) -replace '-', '').ToLower()
}

$lines = foreach ($line in [System.IO.File]::ReadAllLines($example)) {
    if ($line -match '^[A-Z_]+=__GERAR__$') { $line -replace '__GERAR__', (New-Secret) } else { $line }
}
# UTF-8 sem BOM: o BOM estragaria a primeira linha para o Docker Compose.
$utf8 = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText($target, (($lines -join "`n") + "`n"), $utf8)
Write-Host 'Arquivo .env criado com senhas aleatorias.'
