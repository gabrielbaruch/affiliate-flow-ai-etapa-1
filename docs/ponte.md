# Painel na internet, com o sistema no computador

Abre o painel de qualquer celular ou computador, com custo zero, enquanto o seu PC estiver ligado. **Nunca foi usado em um servidor real da Oracle**: foi ensaiado do começo ao fim em um Ubuntu 24.04 simulado.

```
celular ──HTTPS──> ponte (servidor pequeno da Oracle) <──túnel cifrado── seu computador
```

Quem abre o túnel é o computador, então não é preciso mexer no roteador. Os dados e os vídeos ficam no computador; a ponte só repassa.

| Item | O que saber |
|---|---|
| Custo | R$ 0: usa o segundo servidor `VM.Standard.E2.1.Micro` do [plano gratuito](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm) |
| Computador | Ligado, sem suspender e com o Docker aberto. Desligado, o site mostra "Página fora do ar" |
| Velocidade | Depende do envio da sua internet, e o servidor fica nos Estados Unidos |
| Endereço | Um só, para todos os aparelhos. `http://localhost:3000` deixa de funcionar enquanto a ponte está ligada |

## Antes

1. Tenha a chave `oracle` em `C:\Users\SEU_USUARIO\.ssh` e um nome no DuckDNS, como em [oracle.md](oracle.md), passos 2 e 5.
2. No painel, abra **Segurança** e ative a verificação em duas etapas. Sem ela, o script não liga a ponte.
3. Use uma senha longa e exclusiva. Para trocar:

   ```powershell
   docker compose exec api python -m app.cli reset-password
   ```

## 1. Criar o servidor pequeno

No **Cloud Shell**, dentro do site da Oracle, com o `oracle.pub` já enviado:

```bash
curl -fsSL https://raw.githubusercontent.com/gabrielbaruch/affiliate-flow-ai-etapa-1/main/scripts/oracle/criar-servidor.sh -o criar-ponte.sh && bash criar-ponte.sh ponte
```

Anote o **IP público** de `affiliate-ponte`. Ele não mexe em outros servidores.

## 2. Apontar o endereço

No DuckDNS, coloque esse IP em **current ip**, deixe o IPv6 vazio e clique em **update ip**.

## 3. Ligar

No PowerShell do computador, na pasta do sistema:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\ponte.ps1
```

Ele pede o endereço, o IP e um e-mail, prepara o servidor e troca o sistema para o modo de internet, com os mesmos dados. Se parar com erro, corrija o que ele disser e rode de novo.

## Voltar ao modo local

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\ponte.ps1 -Desligar
```

Os dados não mudam. Rode isto antes de voltar a uma versão antiga do sistema.

## Segurança

- O painel fica na internet: a proteção é a sua senha com o código do celular. Há limite de tentativas de login.
- Nenhuma porta é aberta no computador.
- A chave do túnel só serve para o túnel: não abre terminal na ponte nem alcança outra porta.
- O HTTPS termina na ponte. Quem controlar a sua conta da Oracle pode ver o que passa por ela: proteja essa conta com verificação em duas etapas.

## Depois de ligar

- A cópia de segurança e a atualização continuam com os mesmos comandos. Ao atualizar, copie o `.env` antigo, como sempre.
- Instagram e TikTok precisam do novo endereço de retorno, mostrado em **Conexões**.
- O `smoke-test.ps1` só vale no modo local.
- A Oracle pode tomar de volta um servidor gratuito parado. Seus dados não se perdem: crie outro e rode o `ponte.ps1` com o IP novo.

## Se algo der errado

| O que aparece | O que fazer |
|---|---|
| "Página fora do ar no momento" | Ligue o computador, abra o Docker Desktop e espere um minuto |
| `Connection timed out` | Confira o IP e se o servidor está **Running** |
| `Permission denied (publickey)` | O servidor foi criado com outra chave |
| "O endereço não chega a este servidor" | Confira o IP no DuckDNS e rode de novo |
| "Este servidor já tem outro uso" | O IP é de outro servidor, como o da VPN. Nada foi alterado nele |
