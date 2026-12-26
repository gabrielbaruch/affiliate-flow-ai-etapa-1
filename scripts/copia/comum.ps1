# Funcoes usadas por backup.ps1 e restaurar.ps1.
# Texto sem acentos de proposito: o Windows PowerShell 5.1 le este arquivo como ANSI.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)

function Stop-Script([string]$Message) {
    Write-Host ''
    Write-Host "ERRO: $Message" -ForegroundColor Red
    exit 1
}

function Assert-Ready {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { Stop-Script 'O Docker nao foi encontrado.' }
    if (-not (Test-Path (Join-Path $root '.env'))) {
        Stop-Script 'Falta o arquivo .env nesta pasta. Copie o .env da pasta que voce ja usa.'
    }
    # Consulta o banco em uso, sem criar nem recriar servicos.
    docker compose exec -T postgres pg_isready -q -h 127.0.0.1 -U postgres -d affiliate_flow
    if ($LASTEXITCODE -ne 0) {
        Stop-Script 'O banco nao respondeu. Abra o Docker Desktop e suba o sistema: docker compose up -d --wait'
    }
}

function Read-Password([string]$Prompt) {
    $secure = Read-Host -Prompt $Prompt -AsSecureString
    $pointer = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
    try { return [System.Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer) }
    finally { [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer) }
}

function Invoke-Database([string]$Operation) {
    docker compose run --rm -T --no-deps copia-banco $Operation
    if ($LASTEXITCODE -ne 0) { throw "banco: $Operation" }
}

# A senha vai pela entrada padrao, em base64 (so ASCII).
function Invoke-Archive([string]$Password, [string[]]$Arguments) {
    $encoded = [Convert]::ToBase64String([System.Text.Encoding]::UTF8.GetBytes($Password))
    $encoded | docker compose run --rm -T --no-deps copia-arquivo @Arguments
    if ($LASTEXITCODE -ne 0) { throw "arquivo: $($Arguments[0])" }
}
