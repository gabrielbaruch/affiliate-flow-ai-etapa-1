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

Em um `.env` existente, o script só acrescenta chaves novas que faltam; as senhas não mudam. Não envie esse arquivo a ninguém.

## 3. Subir o sistema

```powershell
docker compose up -d --build --wait
```

A primeira vez baixa as imagens e as vozes (cerca de 130 MB, do Hugging Face) e pode levar alguns minutos. As migrações do banco são aplicadas sozinhas.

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
| Desligar a verificação em duas etapas, se perdeu o celular e os códigos | `docker compose exec api python -m app.cli disable-2fa` |
| Abrir o banco | `docker compose exec postgres psql -U postgres -d affiliate_flow` |
| Aplicar uma versão nova ou qualquer mudança nos arquivos | `docker compose up -d --build --wait` |

O sistema roda compilado, que é mais rápido. Só para quem altera o código, este comando faz API e telas recarregarem ao salvar; o worker precisa de `docker compose restart worker`:

```powershell
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build --wait
```

**Apaga todos os dados**, inclusive o administrador:

```powershell
docker compose down -v
```

## Cópia de segurança

Junta o banco e os vídeos gerados em um único arquivo cifrado com uma senha sua. Com o sistema no ar, na pasta do projeto:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\backup.ps1
```

- A senha precisa de 12 caracteres ou mais e é pedida duas vezes. Ela não fica guardada em lugar nenhum: **sem ela a cópia não abre**.
- O arquivo vai para `copias-affiliate-flow`, na sua pasta de usuário. Para outro lugar, acrescente `-Pasta D:\copias`.
- O sistema continua funcionando durante a cópia, e o arquivo é aberto e conferido antes de aparecer como pronto.
- Nenhuma cópia antiga é apagada. Apague você as que não quiser mais e guarde ao menos uma fora do computador.
- O `.env` não entra na cópia. Para voltar em outro computador, instale normalmente e restaure: um `.env` novo serve, mas será preciso conectar de novo as redes sociais e, com a verificação em duas etapas ligada, entrar com um código de recuperação.

Para conferir uma cópia sem mudar nada, troque pelo nome do seu arquivo:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\restaurar.ps1 -Arquivo "$HOME\copias-affiliate-flow\NOME-DO-ARQUIVO.copia" -Conferir
```

## Restaurar uma cópia

**Troca os dados atuais pelos da cópia.** Com o sistema no ar:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\restaurar.ps1 -Arquivo "$HOME\copias-affiliate-flow\NOME-DO-ARQUIVO.copia"
```

O script abre e confere tudo antes, pede que você digite `RESTAURAR` e só troca os dados depois que o banco da cópia foi montado ao lado do atual. Se algo falhar até ali, o sistema continua como estava. Os dados substituídos ficam guardados dentro do Docker até a próxima restauração. Entre com a senha do painel que valia na data da cópia.

A publicação por API volta desligada e os agendamentos que estavam na cópia são cancelados, porque você pode tê-los cancelado ou publicado depois dela. Confira o perfil da rede, ligue de novo na Central e refaça o que faltar.

Uma cópia de versão antiga pode ser restaurada em uma mais nova; o contrário é recusado.

Arquivos `backup.dump` feitos à mão em etapas anteriores continuam válidos; os comandos estão em [validacao-windows.md](validacao-windows.md), parte 5.

## Atualizar para uma etapa nova

Seus dados ficam em volumes do Docker, fora da pasta do projeto.

1. Extraia o ZIP novo em outra pasta e copie para ela o arquivo `.env` da pasta antiga. **Copie antes de rodar qualquer script:** sem o arquivo antigo, senhas novas seriam criadas e não abririam o banco.
2. Acrescente ao `.env` as chaves que a versão nova usa:

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1
   ```

3. Com o sistema **ainda no ar**, abra o PowerShell na pasta nova e faça a cópia de segurança com o `backup.ps1`, como acima.
4. Na pasta nova, suba o sistema. As migrações são aplicadas sozinhas, também se você pular uma etapa:

   ```powershell
   docker compose up -d --build --wait
   ```

Nunca use `docker compose down -v`: o `-v` apaga os dados. Para voltar à versão anterior, veja o plano de volta no documento da etapa.

## Problemas comuns

**"rode scripts/setup.ps1 para criar o .env"**: falta o arquivo `.env`; volte ao passo 2.

**"port is already allocated"**: outro programa usa a porta 3000 ou 8000. Mude `WEB_PORT` ou `API_PORT` no `.env` e rode `docker compose up -d --wait`. Informe as novas portas ao smoke test: `-WebUrl http://localhost:3001 -ApiUrl http://localhost:8001`.

**"password authentication failed"**: o `.env` mudou depois que o banco foi criado. As senhas do PostgreSQL são gravadas só na primeira subida. Restaure o `.env` original ou, se puder perder os dados, rode `docker compose down -v` e suba de novo.

**"Muitas tentativas"**: após 5 erros com o mesmo e-mail, o login fica bloqueado por até 15 minutos.

**"Cannot connect to the Docker daemon"**: abra o Docker Desktop e espere o motor iniciar.

**Vídeo parado "na fila"**: veja se o worker está no ar em Serviços e rode `docker compose up -d --wait`.

**Vídeo com falha**: o motivo aparece em Vídeos, "Tarefas e falhas". Mais detalhes em `docker compose logs worker`.

**"O publicador está parado" na Central**: rode `docker compose up -d --wait`. O motivo aparece em `docker compose logs publicador`.

**Um serviço não fica saudável**: veja o motivo com `docker compose logs migrate api worker web`.
