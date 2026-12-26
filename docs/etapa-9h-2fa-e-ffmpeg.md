# Etapa 9H: verificação em duas etapas e FFmpeg 9

Feita em 26/12/2026, a partir das [propostas](propostas-2fa-e-ffmpeg.md) aprovadas. Custo: R$ 0.

## Verificação em duas etapas (2FA)

**Começa desligada.** Enquanto você não ativar em **Segurança**, o login é o mesmo de antes. O passo a passo está no [guia de uso](guia-de-uso.md#proteja-o-login).

| Regra | Como ficou |
|---|---|
| Só a senha | Não abre nada: vale por 5 minutos, à espera do código |
| Código | Vale uma vez, com 30 segundos de tolerância para cada lado |
| Erros | 5 por tentativa de login e 10 a cada 15 minutos, somando todas |
| Códigos de recuperação | 10, de uso único. O banco guarda só um resumo deles |
| Ao ativar | As outras sessões são encerradas |
| Desligar ou trocar os códigos | Pede senha e código |
| Trocar a senha pelo terminal | Não desliga a verificação |
| Histórico | Registra ativação, uso de recuperação e desligamento, sem nenhum código |

O QR Code é desenhado no próprio sistema: a chave não passa por outro site. No banco, ela fica cifrada com a `TOTP_ENCRYPTION_KEY`, que está no `.env` e só chega à API.

| Se acontecer | O que fazer |
|---|---|
| Perder o celular | Entrar com um código de recuperação, desligar e ativar no aparelho novo |
| Perder o celular e os códigos | `disable-2fa` no terminal. Exige acesso ao computador |
| Perder ou trocar o `.env` | Entrar com um código de recuperação, desligar e ativar de novo |
| Restaurar uma cópia | Volta o que valia na data dela, inclusive códigos de recuperação já usados e verificação desligada. Confira em **Segurança** |

A proteção é contra roubo da senha. Quem controla o computador consegue desligá-la.

**Mudou em relação à proposta:** entrou só um pacote novo, o `segno` (QR Code). O cálculo dos códigos usa a biblioteca `cryptography`, que o projeto já tinha.

## FFmpeg

De 7.0.2, de 2024, para 9.0.2 com 17 correções, de 30/09/2026. Mudou só a versão do pacote `imageio-ffmpeg`. Os vídeos prontos não mudam.

| Comparação, mesmo vídeo nas duas versões | Resultado |
|---|---|
| Com voz e legendas, 15 s | Mesmos 450 quadros; semelhança de 0,998 em 1; legendas idênticas |
| Sem voz, 13 s | Mesmos 390 quadros; semelhança de 0,998 em 1; legendas idênticas |
| Tempo | 35 s e 29 s, contra 34 s e 25 s |
| Tamanho | Diferença menor que 0,4% |

A imagem Docker fica cerca de 130 MB maior.

## Testes

| Verificação | Resultado |
|---|---|
| API | 814 testes passaram, 39 novos, já com o FFmpeg novo |
| Códigos | Conferem com os exemplos do padrão oficial (RFC 6238) |
| QR Code | Lido por um leitor independente |
| Navegador, computador e celular | Ativar, entrar, recuperar, trocar códigos e desligar, em desenvolvimento e em produção local com HTTPS |
| Cópia restaurada com a verificação ligada | O mesmo celular continua entrando |
| Chave do `.env` perdida | O código de recuperação entra |
| `.env` existente | O script acrescenta só a chave nova; as senhas não mudam |
| Segredos nos registros | Nenhum |
| Dependências | Continua um aviso, o do Pillow, sem correção publicada |

## O que não foi possível confirmar

- Um celular real com Google ou Microsoft Authenticator.
- O Windows real: o `setup.ps1` foi testado no PowerShell 7, em Linux.
- Vídeo gravado por celular real com o FFmpeg novo. Os formatos aceitos foram testados com arquivos gerados.

## Plano de volta

A volta desliga a verificação: o login pede só a senha. Faça uma cópia de segurança antes. Na pasta da 9H, um comando por vez:

```powershell
docker compose stop web api worker publicador
```

```powershell
docker compose run --rm migrate alembic downgrade 0011
```

Depois, na pasta da 9G:

```powershell
docker compose up -d --build --wait
```
