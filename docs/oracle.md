# Colocar no ar no servidor gratuito da Oracle

Do cadastro até o site com HTTPS. **Nada aqui foi executado em um servidor real da Oracle**: o instalador foi ensaiado em um Ubuntu simulado, e o sistema, em processador ARM emulado. O que foi testado está no [fim da página](#o-que-foi-testado).

## Antes de começar

| Item | O que saber |
|---|---|
| Custo | R$ 0 dentro do [limite gratuito](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm): 2 processadores ARM, 12 GB de memória e 200 GB de disco, somando tudo o que você criar |
| Cartão | A Oracle pede um de crédito, ou de débito que funcione como crédito. Pré-pago e virtual não servem. [Segundo ela](https://www.oracle.com/cloud/free/faq/), só há cobrança se você mudar para a conta paga: **não aceite "Upgrade" nem "Pay As You Go"** |
| Falta de vaga | O servidor ARM gratuito às vezes não está disponível ("Out of host capacity"). É preciso tentar de novo em outro horário |
| Servidor parado | A Oracle pode tomar de volta um servidor gratuito quando, por 7 dias, processador, rede e memória ficam abaixo de 20%. Este sistema usa pouco, então **isso pode acontecer**. Guarde cópias fora dele |
| Mudança de regra | Em 2026 a Oracle [cortou o limite gratuito pela metade](https://infoq.com/news/2026/07/oracle-cloud-free-tier-limits/). Pode mudar de novo |

**Nunca envie a ninguém, nem em conversas de suporte:** senha da Oracle, dados do cartão, o arquivo de chave `oracle` (sem `.pub`), o token do DuckDNS ou o `.env.production`.

## 1. Criar a conta

1. Abra <https://www.oracle.com/cloud/free/> e escolha **Start for free**.
2. Em **Home Region**, escolha uma região do Brasil. **Não dá para trocar depois**, e o servidor gratuito só pode ser criado nela.
3. Use uma senha exclusiva e ative a verificação em duas etapas da própria Oracle.

## 2. Criar a chave de acesso

A chave substitui a senha para entrar no servidor. No PowerShell do seu computador:

```powershell
New-Item -ItemType Directory -Force $HOME\.ssh | Out-Null
```

```powershell
ssh-keygen -t ed25519 -f $HOME\.ssh\oracle
```

Ele pede uma senha para a chave: escolha uma e guarde. São criados dois arquivos: `oracle`, que é secreto, e `oracle.pub`, que pode ser enviado à Oracle.

## 3. Criar o servidor

No painel da Oracle, abra o menu e vá em **Compute > Instances > Create instance**. Os nomes podem variar um pouco.

| Campo | Valor |
|---|---|
| Name | `affiliate-flow` |
| Image | **Canonical Ubuntu 24.04**, versão **aarch64**. Não escolha a "Minimal" |
| Shape | **Ampere > VM.Standard.A1.Flex**, com **2 OCPU e 6 GB** de memória |
| Rede | Criar uma nova, com sub-rede pública e **Assign a public IPv4 address** ligado |
| SSH keys | **Upload public key file**: o arquivo `oracle.pub`, em `C:\Users\SEU_USUARIO\.ssh` |
| Boot volume | 100 GB |

Confira se aparece **Always Free-eligible** antes de criar. Anote o **Public IP address**.

### Se faltar vaga

O `scripts/oracle/criar-servidor.sh` repete o pedido até conseguir, com as ferramentas oficiais da Oracle e dentro da sua conta. Ele cria uma rede própria, já com as portas do passo 4 liberadas, tenta 2 OCPU e depois 1 em cada **Availability domain**, espera 5 minutos e recomeça, por até 10 horas. Cria um único servidor e para. Também para se o disco fosse passar de 200 GB ou se já houver outro servidor A1.

1. No painel, abra o **Cloud Shell** (ícone de terminal, no alto, à direita).
2. No menu do Cloud Shell, use **Upload** para enviar `criar-servidor.sh` e `oracle.pub`. **Nunca envie o arquivo `oracle`**, sem `.pub`.
3. Rode:

   ```bash
   bash criar-servidor.sh
   ```

Deixe a aba aberta e o computador ligado. O Cloud Shell é gratuito, mas [encerra depois de 60 minutos sem uso](https://docs.oracle.com/en-us/iaas/Content/API/Concepts/cloudshellintro.htm): se fechar, rode de novo, que nada fica duplicado. Testado só com uma Oracle simulada.

## 4. Liberar o site no painel

Se o servidor foi criado pelo script acima, pule este passo.

Na página do servidor, abra a sub-rede (**Subnet**), depois a **Security List** e escolha **Add Ingress Rules**. Crie duas regras:

| Source CIDR | IP Protocol | Destination Port |
|---|---|---|
| `0.0.0.0/0` | TCP | `80` |
| `0.0.0.0/0` | TCP | `443` |

Não abra nenhuma outra porta. A 22, usada para administrar o servidor, já vem liberada.

## 5. Criar o endereço gratuito

1. Entre em <https://www.duckdns.org> e crie um nome, por exemplo `minhasofertas`.
2. Em **current ip**, coloque o IP público do servidor e salve. Deixe o IPv6 vazio.

O endereço será `minhasofertas.duckdns.org`. O DuckDNS é um serviço gratuito, sem garantia: se ele parar, o site fica inacessível até você usar outro endereço. Um domínio próprio, pago, também funciona.

## 6. Instalar

Entre no servidor, trocando `IP_DO_SERVIDOR`:

```powershell
ssh -i $HOME\.ssh\oracle ubuntu@IP_DO_SERVIDOR
```

Na primeira vez, responda `yes`. A partir daqui os comandos rodam no servidor:

```bash
sudo git clone https://github.com/gabrielbaruch/affiliate-flow-ai-etapa-1.git /opt/affiliate-flow
```

```bash
cd /opt/affiliate-flow && sudo scripts/vps/instalar.sh
```

O instalador pergunta o endereço e um e-mail e faz o resto: programas, proteção, sistema, HTTPS, cópia diária e conferência. No meio, pede para você criar o administrador.

**Se parar com erro, corrija o que ele disser e rode o mesmo comando de novo.** O que já está pronto é mantido. Deve terminar com "Tudo certo." e o endereço do site.

## 7. Logo depois

1. Abra o site, entre e ative a verificação em duas etapas em **Segurança**. O painel agora está na internet.
2. Guarde as senhas do servidor em um gerenciador de senhas. Sem elas, as cópias não abrem:

   ```bash
   sudo cat /opt/affiliate-flow/.env.production
   ```

A página pública de ofertas só aparece quando você a publicar no painel.

## 8. Levar os dados do computador

**Troca tudo o que estiver no servidor pelo que está no computador**, inclusive o administrador.

1. No computador, na pasta do projeto, faça uma cópia e guarde a senha dela:

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\scripts\backup.ps1
   ```

2. Envie o arquivo, trocando o nome e o IP:

   ```powershell
   scp -i $HOME\.ssh\oracle "$HOME\copias-affiliate-flow\NOME-DO-ARQUIVO.copia" ubuntu@IP_DO_SERVIDOR:
   ```

3. No servidor:

   ```bash
   cd /opt/affiliate-flow && sudo scripts/vps/restaurar.sh /home/ubuntu/NOME-DO-ARQUIVO.copia
   ```

4. Troque a senha do painel por uma longa e exclusiva, já que agora ele está na internet:

   ```bash
   sudo scripts/vps/compose.sh exec api python -m app.cli reset-password
   ```

5. Entre no site. Se a verificação em duas etapas já estava ligada no computador, use um código de recuperação, desligue e ative de novo.
6. Desligue o sistema do computador, para não ter dois funcionando. Os dados dele ficam guardados:

   ```powershell
   docker compose down
   ```

As redes sociais precisam ser conectadas de novo, agora com o endereço novo nos aplicativos da Meta e da TikTok.

## 9. Cópia fora do servidor

O servidor faz uma cópia cifrada por dia, mas ela se perde junto com ele. **Toda semana**, no computador, um comando por vez:

```powershell
ssh -i $HOME\.ssh\oracle ubuntu@IP_DO_SERVIDOR "sudo sh -c 'install -o ubuntu -m 600 `$(ls /var/backups/affiliate-flow/*.gpg | tail -n 1) /home/ubuntu/ultima-copia.tar.gpg'"
```

```powershell
scp -i $HOME\.ssh\oracle ubuntu@IP_DO_SERVIDOR:ultima-copia.tar.gpg "$HOME\copias-affiliate-flow"
```

Com esse arquivo e o `.env.production` guardado, dá para refazer tudo em outro servidor: veja [Restauração](producao.md#restauração).

## Se algo der errado

| O que aparece | O que fazer |
|---|---|
| "Out of host capacity" | Use o [script de repetição](#se-faltar-vaga). Ou tente de novo em outro horário, com outro **Availability domain**, se houver, ou com 1 OCPU (os vídeos demoram mais) |
| `Connection timed out` no `ssh` | Confira o IP e se o servidor está **Running** |
| `Permission denied (publickey)` | Confira se usou `-i $HOME\.ssh\oracle` e o usuário `ubuntu` |
| "ainda não aponta para lugar nenhum" | Confira o nome e o IP no DuckDNS e espere alguns minutos |
| "O endereço não chega a este servidor" | Faltam as regras das portas 80 e 443 do passo 4, ou o IP está errado |

Atualizações, comandos do dia a dia e outros problemas: [producao.md](producao.md).

## Para desistir

No painel da Oracle, abra o servidor e escolha **More actions > Terminate**, marcando a opção que apaga o disco. **Isso apaga os dados do servidor.** Faça antes uma cópia fora dele. O sistema do computador continua como estava.

## O que foi testado

Em 26/12/2026, sem conta na Oracle e sem publicar nada:

| Verificação | Resultado |
|---|---|
| Programas usados | Todos têm versão ARM, inclusive a mesma versão do FFmpeg |
| Instalador, em um Ubuntu 24.04 simulado com o firewall da Oracle | Foi até "Tudo certo.", com certificado emitido por um servidor de testes. Rodar de novo depois de um erro funcionou |
| Testes da API em ARM emulado | 193 de login, segurança, 2FA, conexões, tarefas e banco passaram, e mais 9 de geração de vídeo |
| Voz em ARM emulado | Duas falas geradas, com o tempo exato de cada palavra, como no processador comum |
| Sistema completo em ARM emulado, com HTTPS | Login, 2FA, foto, vídeo sem narração e cópia de segurança |
| Cópia `.copia` do computador restaurada no servidor | Banco e vídeos chegaram; senha errada e cópia de versão mais nova são recusadas |

A emulação é dezenas de vezes mais lenta. Por isso, não rodei em ARM todos os 814 testes: parte dos que têm limite de tempo não termina nela. A velocidade real só dá para medir no servidor.

**Falta confirmar em um servidor de verdade:** o cadastro e as telas da Oracle, o firewall real, o Let's Encrypt com o DuckDNS, reiniciar o servidor e o tempo para gerar um vídeo.
