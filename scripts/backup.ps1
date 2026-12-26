# Copia de seguranca cifrada: banco e videos em um unico arquivo.
# Uso: powershell -ExecutionPolicy Bypass -File .\scripts\backup.ps1 [-Pasta D:\copias]
param([string]$Pasta = (Join-Path $HOME 'copias-affiliate-flow'))
. (Join-Path $PSScriptRoot 'copia/comum.ps1')
Push-Location $root
try {
    Assert-Ready
    New-Item -ItemType Directory -Force -Path $Pasta | Out-Null
    $Pasta = (Resolve-Path -LiteralPath $Pasta).ProviderPath
    $env:COPIAS_DIR = $Pasta

    Write-Host 'Crie uma senha para esta copia, com 12 caracteres ou mais.'
    Write-Host 'Guarde a senha: sem ela ninguem consegue abrir o arquivo, nem este sistema.'
    $password = Read-Password 'Senha da copia'
    if ($password.Length -lt 12) { Stop-Script 'A senha precisa de 12 caracteres ou mais. Nada foi feito.' }
    if ($password -cne (Read-Password 'Repita a senha')) { Stop-Script 'As senhas nao sao iguais. Nada foi feito.' }

    $name = 'affiliate-flow-' + (Get-Date -Format 'yyyy-MM-dd-HHmmss') + '.copia'
    try {
        Write-Host '1/2 Copiando o banco'
        Invoke-Database 'copiar'
        Write-Host '2/2 Juntando os videos, cifrando e conferindo'
        Invoke-Archive $password @('guardar', $name)
    } catch {
        Stop-Script "A copia NAO foi concluida ($($_.Exception.Message)). Seus dados nao foram alterados."
    }
    $file = Join-Path $Pasta $name
    if (-not (Test-Path -LiteralPath $file)) { Stop-Script 'O arquivo da copia nao apareceu na pasta.' }
    Write-Host ''
    Write-Host ("Copia pronta e conferida: {0} ({1:N1} MB)" -f $file, ((Get-Item -LiteralPath $file).Length / 1MB)) -ForegroundColor Green
    Write-Host 'Guarde tambem uma copia deste arquivo fora deste computador.'
} finally {
    Pop-Location
    Remove-Item Env:COPIAS_DIR -ErrorAction SilentlyContinue
}
