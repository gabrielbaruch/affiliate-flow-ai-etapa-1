# Cria o .env com senhas aleatorias. Em um .env existente, so acrescenta chaves novas que faltam.
# Texto sem acentos de proposito: o Windows PowerShell 5.1 le este arquivo como ANSI.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$example = Join-Path $root '.env.example'
$target = Join-Path $root '.env'

function New-Secret {
    $bytes = New-Object byte[] 32
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
    return ([System.BitConverter]::ToString($bytes) -replace '-', '').ToLower()
}

function Save-Lines($content, [string]$path) {
    # UTF-8 sem BOM: o BOM estragaria a primeira linha para o Docker Compose.
    $utf8 = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText($path, (($content -join "`n") + "`n"), $utf8)
}

if (Test-Path -LiteralPath $target) {
    # Senhas em uso nunca mudam. Estas chaves surgiram depois da primeira versao.
    $current = @([System.IO.File]::ReadAllLines($target))
    $added = @()
    foreach ($name in 'CONNECTIONS_KEY', 'TOTP_ENCRYPTION_KEY') {
        if (@($current | Where-Object { $_ -match "^$name=\s*\S" }).Count -eq 0) {
            $current = @($current | Where-Object { $_ -notmatch "^$name=" }) + "$name=$(New-Secret)"
            $added += $name
        }
    }
    if ($added.Count -eq 0) {
        Write-Host 'O arquivo .env ja existe e esta completo; nada foi alterado.'
        exit 0
    }
    # Grava ao lado e troca: uma queda no meio nao estraga o arquivo.
    Save-Lines $current "$target.novo"
    Move-Item -LiteralPath "$target.novo" -Destination $target -Force
    Write-Host "Acrescentado ao .env: $($added -join ', '). As senhas atuais nao mudaram."
    exit 0
}

$lines = foreach ($line in [System.IO.File]::ReadAllLines($example)) {
    if ($line -match '^[A-Z_]+=__GERAR__$') { $line -replace '__GERAR__', (New-Secret) } else { $line }
}
Save-Lines $lines $target
Write-Host 'Arquivo .env criado com senhas aleatorias.'
