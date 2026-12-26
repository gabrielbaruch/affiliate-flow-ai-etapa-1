# Instalação no Windows

Para Windows 10 (22H2) ou 11, 64 bits. Recomendado: 8 GB de RAM e 10 GB livres em disco.

Você só precisa do Docker Desktop. Python, Node.js, PostgreSQL e Redis rodam dentro dos containers.

## 1. Instalar o WSL 2 e o Docker Desktop

1. Abra o PowerShell **como administrador** e rode:

   ```powershell
   wsl --install
   ```

2. Reinicie o computador.
3. Instale o Docker Desktop: <https://docs.docker.com/desktop/setup/install/windows-install/>. Mantenha marcada a opção de usar o WSL 2.
4. Abra o Docker Desktop e espere o indicador mostrar que o motor está rodando.
5. Em um PowerShell comum, confira:

   ```powershell
   docker compose version
   ```

## 2. Preparar o projeto

Coloque a pasta em um caminho curto, como `C:\dev\affiliate-flow-ai`. Evite pastas sincronizadas pelo OneDrive.

```powershell
cd C:\dev\affiliate-flow-ai
```

Crie o `.env` com senhas aleatórias:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1
```

O script não sobrescreve um `.env` existente. Não envie esse arquivo a ninguém.

## 3. Subir o sistema

```powershell
docker compose up -d --build --wait
```

A primeira vez baixa as imagens e pode levar alguns minutos. As migrações do banco são aplicadas sozinhas.

## 4. Criar o administrador

```powershell
docker compose exec api python -m app.cli create-admin
```

Informe um e-mail e uma senha de 12 a 128 caracteres. A senha não aparece enquanto você digita. Só pode existir um administrador; o próprio banco recusa um segundo.

## 5. Entrar

Abra <http://localhost:3000>. Use `localhost`, não `127.0.0.1`: o login recusa outras origens.

Para conferir todos os serviços:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\smoke-test.ps1
```

## Dia a dia

| Para | Comando |
|---|---|
| Ver o estado | `docker compose ps` |
| Ver os logs | `docker compose logs -f api worker web` |
| Parar, mantendo os dados | `docker compose down` |
| Subir de novo | `docker compose up -d --wait` |
| Trocar a senha e encerrar as sessões | `docker compose exec api python -m app.cli reset-password` |
| Abrir o banco | `docker compose exec postgres psql -U postgres -d affiliate_flow` |
| Aplicar alterações no worker | `docker compose restart worker` |
| Atualizar após mudar dependências ou configuração | `docker compose up -d --build --wait` |

API e frontend recarregam sozinhos ao salvar arquivos em `apps/api/app` e `apps/web/src`.

**Apaga todos os dados**, inclusive o administrador:

```powershell
docker compose down -v
```

## Atualizar para uma etapa nova

Seus dados ficam em volumes do Docker, fora da pasta do projeto.

1. Na pasta atual, faça uma cópia de segurança do banco:

   ```powershell
   docker compose exec postgres pg_dump -U postgres -d affiliate_flow -Fc -f /tmp/backup.dump
   ```

   ```powershell
   docker compose cp postgres:/tmp/backup.dump .\backup.dump
   ```

2. Pare o sistema com `docker compose down`, **sem** `-v`.
3. Extraia o ZIP novo em outra pasta e copie para ela o arquivo `.env` da pasta antiga. Não rode o `setup.ps1`: senhas novas não abririam o banco existente.
4. Na pasta nova, suba o sistema. As migrações são aplicadas sozinhas, também se você pular uma etapa:

   ```powershell
   docker compose up -d --build --wait
   ```

O arquivo `backup.dump` não inclui os vídeos gerados, que ficam em outro volume e podem ser gerados de novo. Baixe pelo painel os que quiser guardar.

## Restaurar a cópia do banco

**Substitui os dados atuais pelos do arquivo.** Com o sistema no ar, na pasta do projeto:

```powershell
docker compose stop web api worker
```

```powershell
docker compose cp .\backup.dump postgres:/tmp/backup.dump
```

```powershell
docker compose exec postgres pg_restore -U postgres -d affiliate_flow --clean --if-exists --single-transaction --exit-on-error /tmp/backup.dump
```

```powershell
docker compose up -d --wait
```

Se algo falhar no terceiro comando, o banco continua como estava.

## Problemas comuns

**"rode scripts/setup.ps1 para criar o .env"**: falta o arquivo `.env`; volte ao passo 2.

**"port is already allocated"**: outro programa usa a porta 3000 ou 8000. Mude `WEB_PORT` ou `API_PORT` no `.env` e rode `docker compose up -d --wait`. Informe as novas portas ao smoke test: `-WebUrl http://localhost:3001 -ApiUrl http://localhost:8001`.

**"password authentication failed"**: o `.env` mudou depois que o banco foi criado. As senhas do PostgreSQL são gravadas só na primeira subida. Restaure o `.env` original ou, se puder perder os dados, rode `docker compose down -v` e suba de novo.

**"Muitas tentativas"**: após 5 erros com o mesmo e-mail, o login fica bloqueado por até 15 minutos.

**"Cannot connect to the Docker daemon"**: abra o Docker Desktop e espere o motor iniciar.

**Vídeo parado "na fila"**: veja se o worker está no ar em Serviços e rode `docker compose up -d --wait`.

**Vídeo com falha**: o motivo aparece em Vídeos, "Tarefas e falhas". Mais detalhes em `docker compose logs worker`.

**Um serviço não fica saudável**: veja o motivo com `docker compose logs migrate api worker web`.
