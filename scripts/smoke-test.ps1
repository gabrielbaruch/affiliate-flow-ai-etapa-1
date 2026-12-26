# Confere se a pilha local respondeu. Rode depois de "docker compose up -d --build --wait".
param(
    [string]$WebUrl = 'http://localhost:3000',
    [string]$ApiUrl = 'http://localhost:8000'
)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Net.Http
$handler = New-Object System.Net.Http.HttpClientHandler
$handler.AllowAutoRedirect = $false
$client = New-Object System.Net.Http.HttpClient($handler)
$client.Timeout = [TimeSpan]::FromSeconds(60)
$script:failures = 0

function Test-Endpoint([string]$Name, [string]$Url, [int]$Expected) {
    try {
        $response = $client.GetAsync($Url).GetAwaiter().GetResult()
        $status = [int]$response.StatusCode
    } catch {
        $status = 0
    }
    if ($status -eq $Expected) {
        Write-Host "[OK]    $Name ($status)"
    } else {
        Write-Host "[FALHA] $Name (esperado $Expected, recebido $status)"
        $script:failures++
    }
}

Test-Endpoint 'API no ar' "$ApiUrl/api/v1/health/live" 200
Test-Endpoint 'Banco, migracoes e Redis' "$ApiUrl/api/v1/health/ready" 200
Test-Endpoint 'Frontend no ar' "$WebUrl/healthz" 200
Test-Endpoint 'Frontend alcanca a API' "$WebUrl/api/v1/health/ready" 200
Test-Endpoint 'Tela de login' "$WebUrl/login" 200
Test-Endpoint 'Painel sem login redireciona' "$WebUrl/dashboard" 307
Test-Endpoint 'API sem login recusa' "$ApiUrl/api/v1/system/status" 401

if ($script:failures -gt 0) { exit 1 }
Write-Host 'Tudo certo.'
