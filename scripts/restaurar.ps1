# Confere ou restaura uma copia feita por backup.ps1.
# Uso: powershell -ExecutionPolicy Bypass -File .\scripts\restaurar.ps1 -Arquivo C:\...\nome.copia [-Conferir]
#   -Conferir  so abre e verifica; nao muda nada
param([Parameter(Mandatory = $true)][string]$Arquivo, [switch]$Conferir)
. (Join-Path $PSScriptRoot 'copia/comum.ps1')
if (-not (Test-Path -LiteralPath $Arquivo -PathType Leaf)) { Stop-Script "Arquivo nao encontrado: $Arquivo" }
$file = Get-Item -LiteralPath $Arquivo
Push-Location $root
try {
    Assert-Ready
    $env:COPIAS_DIR = $file.DirectoryName
    $password = Read-Password 'Senha da copia'
    Write-Host 'Abrindo e conferindo'
    $open = @('abrir', $file.Name)
    if ($Conferir) { $open += 'so-conferir' }
    try { Invoke-Archive $password $open } catch { Stop-Script 'Nada foi alterado.' }
    if ($Conferir) {
        Write-Host 'Copia integra. Nada foi alterado.' -ForegroundColor Green
        exit 0
    }

    Write-Host ''
    Write-Host 'Os dados atuais serao trocados pelos da copia. O sistema para durante a troca.'
    if ((Read-Host 'Digite RESTAURAR para continuar') -cne 'RESTAURAR') {
        Invoke-Database 'limpar'
        Stop-Script 'Cancelado. Nada foi alterado.'
    }

    $swapped = $false
    try {
        Write-Host '1/4 Restaurando ao lado dos dados atuais'
        Invoke-Database 'preparar'
        Invoke-Archive $password @('preparar-videos', $file.Name)
        Write-Host '2/4 Parando o sistema'
        docker compose stop web api worker publicador
        if ($LASTEXITCODE -ne 0) { throw 'parada' }
        Write-Host '3/4 Trocando os dados'
        Invoke-Database 'trocar'
        $swapped = $true
        # A fila guarda pedidos do banco antigo.
        docker compose exec -T redis redis-cli FLUSHALL
        if ($LASTEXITCODE -ne 0) { throw 'fila' }
        Invoke-Archive $password @('trocar-videos', $file.Name)
    } catch {
        $reason = $_.Exception.Message
        if ($swapped) {
            Stop-Script "O banco foi trocado, mas a restauracao parou depois disso ($reason). Rode este comando de novo com o mesmo arquivo."
        }
        docker compose up -d --wait
        docker compose run --rm -T --no-deps copia-banco limpar
        Stop-Script "A restauracao parou ($reason). Os dados atuais nao foram trocados."
    }
    Write-Host '4/4 Subindo o sistema'
    docker compose up -d --wait
    if ($LASTEXITCODE -ne 0) { Stop-Script 'Os dados foram restaurados, mas o sistema nao subiu. Veja: docker compose ps' }
    Write-Host ''
    Write-Host 'Restauracao concluida. Entre no painel com a senha que valia na data da copia.' -ForegroundColor Green
    Write-Host 'Os dados de antes ficam guardados dentro do Docker ate a proxima restauracao.'
} finally {
    Pop-Location
    Remove-Item Env:COPIAS_DIR -ErrorAction SilentlyContinue
}
