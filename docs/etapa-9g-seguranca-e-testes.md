# Etapa 9G: segurança, testes e documentação

> **Retrato da etapa.** O 2FA e a troca do FFmpeg, pendentes aqui, foram feitos depois: [etapa-9h-2fa-e-ffmpeg.md](etapa-9h-2fa-e-ffmpeg.md).

Revisão final da Etapa 9, 26/12/2026. **Tudo foi testado com redes simuladas. Nenhuma conta real foi conectada e nada foi publicado.** O sistema mostra as contas como não validadas até você fazer o primeiro teste.

## O que a revisão encontrou e corrigiu

| Gravidade | Problema | Correção |
|---|---|---|
| **Alta** | Restaurar uma cópia antiga podia reviver um agendamento já cancelado, ou continuar um envio antigo, e publicar sem nova autorização | A restauração desliga a publicação, cancela o que esperava e marca o que estava no meio como "Resultado incerto", que só consulta a rede. Vale para Windows e VPS |
| Baixa | A porta de saída conferia só o final do endereço da TikTok | Agora confere o endereço inteiro |
| Baixa | No computador, os registros dos serviços cresciam sem limite | No máximo 30 MB por serviço |
| Baixa | PostgreSQL e Redis locais mudavam de versão sozinhos | Mesmas versões exatas da produção |
| Baixa | A verificação da VPS não olhava a porta de saída | Incluída |

## Módulo 9: exigências de segurança

| Exigência | Como é atendida |
|---|---|
| OAuth oficial | Login no site da rede, com prova de origem de uso único, presa ao navegador e válida por 10 minutos |
| Acessos cifrados | AES-256-GCM. A chave fica no `.env`, fora do banco e da cópia |
| Nunca guardar senhas das redes | Não existe campo nem tela para isso |
| Revogação | "Desconectar" pede a revogação à rede e apaga o acesso daqui, mesmo se ela não responder |
| Proteção de sessões | Senha com Argon2id, sessão no servidor, 60 minutos sem uso ou 12 horas, limite de tentativas |
| Controle de permissões | Há um só administrador. Cada serviço recebe só o que precisa: apenas a API e o publicador têm as chaves das redes |
| Auditoria de ações | Histórico com quem, quando e o quê. O banco recusa alterar ou apagar registros |
| Sem duplicidade | Garantida pelo banco, por rascunho e por vídeo em cada conta |
| Idempotência | Pedido repetido devolve o mesmo registro; depois do passo que publica, nada é reenviado |
| Logs sem segredos | Testado: nem acessos, nem códigos de login, nem respostas das redes |
| Backup | Cifrado, com banco e vídeos, conferido ao terminar |
| Migrações reversíveis | Ida e volta testadas em todas, da 0007 à 0011 também com dados |

**Fora da lista, e ainda pendente:** o segundo fator no login (2FA).

## Módulo 10: onde cada item é testado

| Item pedido | Testes |
|---|---|
| OAuth, validade, desconexão | `test_connections.py` |
| Importação de URLs, plataformas, associação, duplicados | `test_imports.py`, `test_platforms.py`, `test_products.py`, `test_affiliate_links.py` |
| Conversão assistida | `test_conversions.py` |
| Roteiros | `test_content.py`, `test_claims.py`, `test_studio.py` |
| Storyboard | `test_studio.py` |
| Narração | `apps/voz/tests`, com fala real; `test_studio.py` |
| Legendas, renderização, qualidade do MP4 | `test_video.py`, `test_video_render.py`, `test_studio_render.py` |
| Publicação de teste | `test_publishing.py`, **com rede simulada**. A real depende da sua autorização |
| Tratamento de falhas | `test_publishing.py`: queda, demora, recusa, resposta perdida ou estranha, acesso revogado no meio |
| Proteção de credenciais | `test_connections.py`, `test_publishing.py`, `test_gateway.py`, `test_security.py` |

## Resultados

| Verificação | Resultado |
|---|---|
| API | 775 testes passaram |
| Serviço de voz | 39 passaram, sem acesso à rede |
| Frontend | 7 testes; tipos, estilo e compilação sem erro |
| Linhas da API executadas pelos testes | 98% |
| Navegador, fluxo do produto à publicação simulada | Sem falha |
| Produção local em HTTPS | Fluxo completo e telas novas, sem violação da política contra scripts |
| Isolamento na produção | Seis serviços com disco só de leitura e sem privilégios; o publicador só sai pela porta de saída |
| Restauração com agendamento pendente | Nada foi publicado, com os scripts do Windows (em PowerShell no Linux) e da VPS |
| Segredos no histórico do Git | Nenhum |
| `npm audit` e `pip-audit` | 0 avisos no frontend e na voz; 1 na API, o do Pillow |
| Imagens da API e da voz (Trivy) | Avisos do Debian ainda sem correção publicada; nenhum com correção pendente |

## Riscos que continuam

| Risco | Gravidade | O que fazer |
|---|---|---|
| Nunca usado com contas reais | Alta para o uso | Fazer o [primeiro teste](etapa-9f-publicacao.md#como-fazer-o-primeiro-teste-real) com um vídeo que possa ser apagado |
| Sem 2FA | Média no computador; alta na internet | Decidir sobre a [proposta](propostas-2fa-e-ffmpeg.md) |
| FFmpeg 7.0.2, de 2024 | Média, contida pelo isolamento | Idem; a troca já foi ensaiada em cópia |
| Pillow 13.0.0, CVE-2026-137940 | Baixa: a função afetada não é usada | Atualizar quando sair a 13.1.0 |
| Avisos nas imagens oficiais do PostgreSQL, do Redis e do Node | Baixa: sem exposição direta | Atualizar quando saírem imagens novas |
| Regras das redes e dos programas de afiliado | Média | Ler os termos e guardar as respostas |
| Quem usa o seu computador lê o `.env` | Média | Senha no Windows e disco cifrado |
| Repositório público | Média | Torná-lo privado, se preferir |
| Scripts em Windows PowerShell 5.1 | Baixa | A versão da 9B funcionou no seu computador; as mudanças seguintes só foram testadas no PowerShell 7 |

## Decisões que são suas

1. **2FA.** Recomendado, e indispensável antes de colocar o painel na internet.
2. **FFmpeg 9.** Recomendado; muda uma dependência.
3. **Primeiro teste real** com Instagram ou TikTok.
4. **Repositório privado.**

## Custos

R$ 0. Nenhum serviço, API ou assinatura foi contratado, e nenhuma dependência nova entrou nesta etapa.

## Plano de volta

Esta etapa não muda o banco. Para voltar, suba o sistema pela pasta da 9F:

```powershell
docker compose up -d --build --wait
```

Se restaurar uma cópia pela 9F, os agendamentos antigos podem voltar a valer. Confira a Central logo em seguida.
