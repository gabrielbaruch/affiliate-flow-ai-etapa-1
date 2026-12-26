# Roteiro de validação no Windows

Marque cada item e anote o que der errado. Use dados fictícios, com a palavra TESTE nos nomes.

**Já usa o sistema neste computador?** Faça antes a cópia da parte 5. Os comandos deste roteiro não apagam dados. **Não rode `docker compose down -v`**, que apaga tudo.

Se pedir ajuda, envie as mensagens de erro, **nunca o conteúdo do `.env`**.

## 1. Ambiente

```powershell
Get-ComputerInfo -Property OsName, OsVersion, CsTotalPhysicalMemory, HyperVisorPresent
```

```powershell
$PSVersionTable.PSVersion; wsl --version; docker version; docker compose version
```

- [ ] Windows 11, ou Windows 10 22H2. Confira a sua edição nos [requisitos do Docker](https://docs.docker.com/desktop/setup/install/windows-install/)
- [ ] 8 GB de memória ou mais e 10 GB livres
- [ ] Docker Desktop aberto, com o motor rodando

## 2. Pasta e portas

- [ ] Pasta em `C:\dev\affiliate-flow-ai`, fora do OneDrive
- [ ] As portas 3000 e 8000 não aparecem dentro de nenhuma faixa listada:

```powershell
netsh interface ipv4 show excludedportrange protocol=tcp
```

Se aparecerem, mude `WEB_PORT` e `API_PORT` no `.env` (por exemplo, 3100 e 8100) depois do próximo passo. Salve o `.env` como **UTF-8**; em UTF-16 o Docker não o lê.

## 3. Subir e conferir

Siga os passos 2 a 5 da [instalação](instalacao-windows.md). Depois:

- [ ] `setup.ps1` criou o `.env` e, na segunda vez, disse que nada foi alterado
- [ ] `docker compose ps` mostra cinco serviços como `healthy`
- [ ] `smoke-test.ps1` termina com "Tudo certo."
- [ ] O login funciona em <http://localhost:3000>

## 4. Uso

- [ ] Produto "TESTE" com acentos aparece certo
- [ ] Foto, vídeo do celular e áudio enviados
- [ ] MP4 gerado, baixado e tocando no Windows, com som. Tempo: ____
- [ ] Rascunhos do TikTok e do Instagram aprovados
- [ ] ZIP extraído pelo Explorador de Arquivos; textos com acentos certos no Bloco de Notas
- [ ] CSV aberto no Excel com dois cliques: colunas separadas e acentos certos
- [ ] CSV salvo pelo Excel e importado de volta: a prévia mostra os dados como repetidos

## 5. Cópia de segurança, com os vídeos

A cópia fica **sem cifra**. Guarde em local só seu.

```powershell
docker compose exec postgres pg_dump -U postgres -d affiliate_flow -Fc -f /tmp/backup.dump
```

```powershell
docker compose cp postgres:/tmp/backup.dump .\backup.dump
```

```powershell
docker compose cp worker:/srv/videos .\videos-backup
```

- [ ] `backup.dump` existe e não está vazio
- [ ] `videos-backup` contém os MP4

Guarde junto uma cópia do `.env`. **Não teste a restauração sobre dados reais.** Com dados só de TESTE, siga "Restaurar a cópia do banco" na [instalação](instalacao-windows.md) e devolva os vídeos:

```powershell
docker compose cp .\videos-backup\. worker:/srv/videos
```

- [ ] Depois de restaurar, os dados e o MP4 voltaram

## 6. Ligar e desligar

- [ ] `docker compose stop` e `docker compose up -d --wait` mantêm os dados
- [ ] Reiniciar o Windows sem parar o sistema: ao abrir o Docker Desktop, ele volta sozinho
- [ ] Suspender por 10 minutos e retomar: o painel responde e um vídeo novo é gerado
- [ ] Hora certa depois de suspender. A diferença entre as duas linhas deve ser de poucos segundos (importante para a verificação em duas etapas):

```powershell
[DateTime]::UtcNow.ToString('HH:mm:ss'); docker compose exec api date -u +%H:%M:%S
```

- [ ] Consumo parado. Anote o processador e a memória do `web`:

```powershell
docker stats --no-stream
```

## Resultado

| Item que falhou | Mensagem |
|---|---|
| | |
