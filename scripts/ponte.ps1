# Liga ou desliga o acesso ao painel pela internet, com o sistema rodando neste computador.
# Uso: powershell -ExecutionPolicy Bypass -File .\scripts\ponte.ps1
#      powershell -ExecutionPolicy Bypass -File .\scripts\ponte.ps1 -Desligar
# Texto sem acentos de proposito: o Windows PowerShell 5.1 le este arquivo como ANSI.
param(
    [string]$Endereco,
    [string]$Ip,
    [string]$Email,
    [string]$Chave = (Join-Path $HOME '.ssh/oracle'),
    [switch]$Desligar
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$target = Join-Path $root '.env'
$names = 'COMPOSE_PATH_SEPARATOR', 'COMPOSE_FILE', 'PONTE_DOMAIN', 'PONTE_IP', 'PONTE_HOST_KEY'

function Stop-Script([string]$text) { Write-Host "ERRO: $text" -ForegroundColor Red; exit 1 }
function Write-Step([string]$text) { Write-Host "`n==> $text" -ForegroundColor Cyan }

function Read-Value([string]$value, [string]$label, [string]$pattern, [string]$help) {
    $asked = $value
    while ($true) {
        $asked = "$asked".Trim()
        if ($asked -match $pattern) { return $asked }
        if ($asked) { Write-Host $help -ForegroundColor Yellow }
        $asked = Read-Host $label
    }
}

function Get-Entry([string]$name) {
    $line = [System.IO.File]::ReadAllLines($target) | Where-Object { $_.StartsWith("$name=") } | Select-Object -Last 1
    if ($line) { return $line.Substring($name.Length + 1).Trim() }
    return ''
}

function Save-Entries($entries) {
    # Grava ao lado e troca: uma queda no meio nao estraga o .env, que guarda as senhas do banco.
    $kept = @([System.IO.File]::ReadAllLines($target) | Where-Object { $line = $_; -not ($names | Where-Object { $line.StartsWith("$_=") }) })
    $content = ($kept + $entries) -join "`n"
    [System.IO.File]::WriteAllText("$target.novo", "$content`n", (New-Object System.Text.UTF8Encoding($false)))
    Move-Item -LiteralPath "$target.novo" -Destination $target -Force
}

function Clear-Settings { foreach ($name in $names) { Remove-Item "env:$name" -ErrorAction SilentlyContinue } }

if (-not (Test-Path -LiteralPath $target)) { Stop-Script 'Falta o arquivo .env nesta pasta. Copie o da instalacao atual.' }
Push-Location $root
try {
    Clear-Settings
    docker compose ps -q | Out-Null
    if ($LASTEXITCODE -ne 0) { Stop-Script 'O Docker nao respondeu. Abra o Docker Desktop, espere iniciar e rode de novo.' }

    if ($Desligar) {
        Save-Entries @()
        docker compose up -d --build --wait --remove-orphans
        if ($LASTEXITCODE -ne 0) { Stop-Script 'O acesso pela internet foi desligado, mas o sistema nao subiu. Veja: docker compose ps' }
        Write-Host 'Acesso pela internet desligado. O painel voltou para http://localhost:3000' -ForegroundColor Green
        exit 0
    }

    Write-Step '1/5 Conferindo a protecao do login'
    docker compose exec -T api python -m app.cli check-2fa
    if ($LASTEXITCODE -ne 0) {
        Stop-Script 'Ative a verificacao em duas etapas no painel, em Seguranca, com o sistema no ar. Depois rode de novo.'
    }

    Write-Step '2/5 Conferindo o endereco'
    if (-not (Test-Path -LiteralPath $Chave)) { Stop-Script "Nao achei a chave de acesso em $Chave" }
    if (-not $Endereco) { $Endereco = Get-Entry 'PONTE_DOMAIN' }
    if (-not $Ip) { $Ip = Get-Entry 'PONTE_IP' }
    $Endereco = Read-Value $Endereco 'Endereco do site (ex.: minhasofertas.duckdns.org)' '^([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}$' 'Use letras minusculas, sem barra e sem https://'
    $Ip = Read-Value $Ip 'IP publico do servidor affiliate-ponte' '^\d{1,3}(\.\d{1,3}){3}$' 'O IP tem quatro numeros separados por ponto.'
    Write-Host 'O certificado HTTPS e do Lets Encrypt, gratuito. Informar o e-mail aceita os termos: https://letsencrypt.org/repository/'
    $Email = Read-Value $Email 'Seu e-mail, para avisos do certificado' '^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$' 'Confira o e-mail.'
    try { $found = @([System.Net.Dns]::GetHostAddresses($Endereco) | ForEach-Object { $_.ToString() }) } catch { $found = @() }
    if ($found -notcontains $Ip) {
        Stop-Script "O endereco $Endereco aponta para '$($found -join ', ')', e nao para $Ip. Corrija o current ip no DuckDNS, espere alguns minutos e rode de novo."
    }

    Write-Step '3/5 Criando a chave do tunel'
    # Dois arquivos juntos: o normal e o da ponte. O separador fica fixo para valer em qualquer sistema.
    $env:COMPOSE_PATH_SEPARATOR = ';'
    $env:COMPOSE_FILE = 'docker-compose.yml;docker-compose.ponte.yml'
    $env:PONTE_DOMAIN = $Endereco
    $env:PONTE_IP = $Ip
    docker compose build tunel
    if ($LASTEXITCODE -ne 0) { Stop-Script 'Nao foi possivel montar o tunel. Confira a internet e rode de novo.' }
    $public = "$(docker compose run --rm -T --no-deps tunel chave | Select-Object -Last 1)".Trim()
    if ($public -notmatch '^ssh-ed25519 [A-Za-z0-9+/=]+ [A-Za-z0-9._-]+$') { Stop-Script 'Nao foi possivel criar a chave do tunel.' }

    Write-Step '4/5 Preparando o servidor'
    Write-Host 'Se perguntar se confia no servidor, digite yes. Se pedir, digite a senha da sua chave; ela nao aparece.'
    $script = [System.IO.File]::ReadAllText((Join-Path $root 'scripts/ponte/instalar.sh')) -replace "`r", ''
    $encoded = [Convert]::ToBase64String([System.Text.Encoding]::UTF8.GetBytes($script))
    $remote = "echo $encoded | base64 -d > /tmp/ponte.sh && sudo bash /tmp/ponte.sh $Endereco $Email '$public'"
    $hostKey = "$(ssh -i $Chave -o ServerAliveInterval=30 "ubuntu@$Ip" $remote | Select-Object -Last 1)".Trim()
    if ($LASTEXITCODE -ne 0 -or $hostKey -notmatch '^ssh-ed25519 [A-Za-z0-9+/=]+$') {
        Stop-Script 'O servidor nao ficou pronto. Leia a mensagem acima. O sistema neste computador nao mudou.'
    }

    Write-Step '5/5 Ligando o sistema pela ponte'
    Save-Entries @('COMPOSE_PATH_SEPARATOR=;', 'COMPOSE_FILE=docker-compose.yml;docker-compose.ponte.yml', "PONTE_DOMAIN=$Endereco", "PONTE_IP=$Ip", "PONTE_HOST_KEY=$hostKey")
    Clear-Settings
    docker compose up -d --build --wait --remove-orphans
    if ($LASTEXITCODE -ne 0) { Stop-Script 'O sistema nao subiu. Veja: docker compose ps. Para voltar ao modo local, rode este script com -Desligar.' }
    try {
        [System.Net.ServicePointManager]::SecurityProtocol = [System.Net.SecurityProtocolType]::Tls12
        $status = [int](Invoke-WebRequest -UseBasicParsing -TimeoutSec 20 -Uri "https://$Endereco/login").StatusCode
    } catch { $status = 0 }
    if ($status -ne 200) { Write-Host "Ligado, mas nao consegui conferir daqui. Abra https://$Endereco no celular." -ForegroundColor Yellow; exit 0 }
    Write-Host "Pronto: https://$Endereco" -ForegroundColor Green
    Write-Host 'Neste computador, use esse mesmo endereco. Ele precisa ficar ligado, sem suspender e com o Docker aberto.'
}
finally { Clear-Settings; Pop-Location }
