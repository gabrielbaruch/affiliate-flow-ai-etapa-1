# Guarda no .env os dados dos aplicativos da Meta e da TikTok, sem mostrar as chaves.
# Uso: powershell -ExecutionPolicy Bypass -File .\scripts\configurar-redes.ps1
# Texto sem acentos de proposito: o Windows PowerShell 5.1 le este arquivo como ANSI.
$ErrorActionPreference = 'Stop'
$target = Join-Path (Split-Path -Parent $PSScriptRoot) '.env'
if (-not (Test-Path -LiteralPath $target)) {
    Write-Host 'Falta o arquivo .env nesta pasta. Copie o da instalacao atual e rode de novo.' -ForegroundColor Red
    exit 1
}

function New-Secret {
    $bytes = New-Object byte[] 32
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
    return ([System.BitConverter]::ToString($bytes) -replace '-', '').ToLower()
}

function Read-Value([string]$label, [bool]$hidden) {
    while ($true) {
        if ($hidden) {
            $secure = Read-Host "$label (nao aparece ao digitar; Enter mantem o atual)" -AsSecureString
            $pointer = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
            try { $value = [System.Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer) }
            finally { [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer) }
        } else {
            $value = Read-Host "$label (Enter mantem o atual)"
        }
        $value = "$value".Trim()
        if ($value -match '^[A-Za-z0-9_-]*$') { return $value }
        Write-Host 'Use so letras, numeros, _ e -. Confira se copiou certo.' -ForegroundColor Yellow
    }
}

$script:lines = [System.Collections.Generic.List[string]]@([System.IO.File]::ReadAllLines($target))

function Get-Entry([string]$name) {
    $line = $script:lines | Where-Object { $_.StartsWith("$name=") } | Select-Object -Last 1
    if ($line) { return $line.Substring($name.Length + 1).Trim() }
    return ''
}

function Set-Entry([string]$name, [string]$value) {
    for ($i = $script:lines.Count - 1; $i -ge 0; $i--) {
        if ($script:lines[$i].StartsWith("$name=")) { $script:lines[$i] = "$name=$value"; return }
    }
    $script:lines.Add("$name=$value")
}

# A chave so e criada quando falta: trocar uma chave em uso inutilizaria os acessos guardados.
if (-not (Get-Entry 'CONNECTIONS_KEY')) {
    Set-Entry 'CONNECTIONS_KEY' (New-Secret)
    Write-Host 'Chave de protecao dos acessos criada.'
}

$fields = @(
    @('META_APP_ID', 'Instagram: ID do aplicativo na Meta', $false),
    @('META_APP_SECRET', 'Instagram: chave secreta do aplicativo na Meta', $true),
    @('META_LOGIN_CONFIG_ID', 'Instagram: ID da configuracao de login, se a Meta mostrar um', $false),
    @('TIKTOK_CLIENT_KEY', 'TikTok: client key do Sandbox', $false),
    @('TIKTOK_CLIENT_SECRET', 'TikTok: client secret do Sandbox', $true)
)
Write-Host 'Digite so o que tiver agora. Nada disto deve ir para mensagens ou para o GitHub.'
foreach ($field in $fields) {
    $value = Read-Value $field[1] $field[2]
    if ($value) { Set-Entry $field[0] $value }
}

# Grava ao lado e troca: uma queda no meio nao estraga o .env, que guarda as senhas do banco.
$temporary = "$target.novo"
$utf8 = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText($temporary, (($script:lines -join "`n") + "`n"), $utf8)
Move-Item -LiteralPath $temporary -Destination $target -Force

Write-Host ''
foreach ($field in $fields) {
    $state = if (Get-Entry $field[0]) { 'preenchido' } else { 'vazio' }
    Write-Host ("{0}: {1}" -f $field[0], $state)
}
Write-Host 'Pronto. Para valer, rode: docker compose up -d --wait' -ForegroundColor Green
