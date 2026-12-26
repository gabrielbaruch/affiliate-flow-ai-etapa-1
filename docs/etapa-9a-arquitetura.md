# Etapa 9A: auditoria técnica e desenho das integrações

26/12/2026. **Só análise e desenho.** Nenhum código, banco, dependência ou conta foi alterado, e nada foi publicado.

## Conclusão

| Módulo | Com R$ 0 | Limite principal |
|---|---|---|
| 1. Instagram | **Viável para a sua própria conta**, a confirmar com teste real | Exige conta profissional e aplicativo na Meta |
| 2. TikTok | **Só parcial** | A TikTok não aceita aplicativo feito para postar nas próprias contas; publicação pública direta é improvável |
| 3. Importação de links | **Viável** | Nome, preço e foto vêm de você ou de CSV, não da página da loja |
| 4. Shopee | **Viável de forma assistida** | Existe uma API de afiliados, mas falta confirmar se a sua conta tem acesso |
| 5. Mercado Livre | **Viável só de forma assistida** | Não encontrei API oficial que gere link de afiliado |
| 6. Estúdio de vídeo | **Viável, sem vídeo gerado por IA** | Narração e legendas locais funcionam; gerar cenas por IA exige placa de vídeo |
| 7. Central de publicação | **Viável** | Agendamento só funciona com o computador ligado |
| 8. Painel | **Viável** | Vendas e comissões continuam informadas por você |
| 9 e 10. Segurança e testes | **Viável** | Conexão real só se prova com as suas contas |

As páginas oficiais foram consultadas por busca, porque a rede desta sessão bloqueia o acesso direto a algumas delas. Os pontos marcados **[confirmar]** precisam ser vistos no painel de cada plataforma.

# 1. O que já existe

| Já pronto | Serve para |
|---|---|
| Validação de URL e identificador, Shopee e Mercado Livre | Módulo 3 |
| Produto, link de afiliado, comissão, histórico de alterações | Módulos 3, 4 e 5 |
| Importação de CSV com prévia e desfazer (resultados) | Modelo para o CSV de produtos |
| Provedores de texto independentes | Adaptadores do Módulo 6 |
| Bloqueio de depoimento e experiência inventados | Módulo 6 |
| Conteúdo com versões, 3 modelos de vídeo, fila de renderização | Módulo 6 |
| Rascunhos com aprovação, por rede | Módulo 7 |
| Resultados com origem e evidência | Módulo 8 |

## O que a auditoria encontrou

| Achado | Consequência | Tratamento |
|---|---|---|
| O produto exige preço | Um link importado sem preço não pode virar produto | Fila de importação separada; vira produto quando estiver completo. **Não afrouxa a regra atual** |
| O cookie do painel é `SameSite=Strict` | Na volta do login da Meta ou da TikTok, o navegador não envia a sessão | Um código de uso único, com validade curta, guardado no banco. **O cookie atual não muda** |
| Link curto (`meli.la`, `s.shopee.com.br`) não mostra o produto | Não dá para associar sozinho sem abrir o link | Associar ao pedido de conversão aberto; na dúvida, você escolhe |
| Cenas coladas com corte seco e só uma aproximação de 8% | Vídeo parece apresentação de fotos | Transições, movimentos e texto animado |
| A narração é um arquivo único enviado por você; a legenda segue o tamanho do texto | Fala e legenda não ficam sincronizadas | Narração por cena; a duração real da fala define a cena e a legenda |
| Nada no sistema acessa a internet; na produção, a API e a fila não têm saída | As integrações precisam dela | Serviço próprio para publicar, único com acesso, só aos endereços das plataformas |
| Mídias ficam dentro do banco | Muitas narrações aumentam o backup | Narração gerada vai para o volume de vídeos e pode ser refeita |

# 2. Regras das plataformas

## Instagram

- **Sem revisão da Meta para a sua conta.** Aplicativo que atende só uma conta própria pode usar o [acesso padrão, sem App Review](https://developers.facebook.com/documentation/instagram-platform/app-review).
- **Conta profissional** (comercial ou criador de conteúdo) é obrigatória.
- **Limite** de [100 publicações em 24 horas](https://developers.facebook.com/documentation/instagram-platform/content-publishing) por API. Outra página oficial ainda diz 50, então o sistema consultará o limite.

Há dois caminhos de conexão, e a diferença decide o custo:

| | Login do Instagram | Login do Facebook |
|---|---|---|
| Página do Facebook vinculada | [Não precisa](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-instagram-login) | Precisa |
| Envio do vídeo | O arquivo tem de estar em um **endereço público** na internet | [Aceita envio do seu computador](https://developers.facebook.com/documentation/instagram-platform/content-publishing) |
| Serve sem hospedagem | Não | **Sim** |

**Escolha: login do Facebook**, porque dispensa domínio e hospedagem. O outro fica previsto no adaptador.

**[confirmar]** Se a Meta aceita `localhost` como endereço de retorno; se o aplicativo precisa sair do modo de desenvolvimento para o Reel ficar visível a todos; validade e renovação do acesso nesse caminho.

## TikTok

- Aplicativo sem auditoria só publica em [modo privado, com a conta também privada](https://developers.tiktok.com/docs/en/content-sharing-guidelines).
- As mesmas regras citam como **não aceitável** uma ferramenta para enviar conteúdo às contas que você ou sua equipe administram. É exatamente o caso deste sistema. **Não conte com a aprovação.**
- A [revisão do aplicativo](https://developers.tiktok.com/docs/en/app-review-guidelines) também recusa uso privado ou pessoal e exige site, termos e política de privacidade.
- O [envio como rascunho](https://developers.tiktok.com/docs/en/content-posting-api-get-started-upload-content) deixa o vídeo na caixa de entrada do TikTok, e você conclui no aplicativo. São até 5 rascunhos pendentes por 24 horas.
- Antes da aprovação, há um [ambiente de testes com até 10 contas](https://developers.tiktok.com/docs/en/login-kit-overview). O login de programa instalado [aceita `localhost`](https://developers.tiktok.com/docs/en/login-kit-desktop), com proteção PKCE.

**Escolha:** implementar o rascunho no ambiente de testes e deixar a publicação direta pronta, mas desligada. O pacote ZIP atual continua como caminho garantido.

**[confirmar]** Se o rascunho funciona no ambiente de testes com a sua conta, e por quanto tempo isso é permitido. Validade do acesso: a TikTok publica números diferentes em páginas diferentes; o sistema usará o prazo devolvido em cada conexão.

## Shopee

Existe um [endereço oficial de API para afiliados](https://open-api.affiliate.shopee.com.br/explorer). Projetos de terceiros dizem que ele [gera links e consulta ofertas](https://github.com/luisbbellini/shopee-afiliados-kr4) com um código e um segredo obtidos no painel. **Não encontrei as regras oficiais de acesso.**

**Escolha:** fluxo assistido primeiro. Adaptador da API desligado, ativado só se o seu painel mostrar a opção e você confirmar os termos. Essa API é diferente da [plataforma para lojistas](https://seller.br.shopee.cn/edu/article/3445/API--Access-Request-Process), que exige CNPJ.

## Mercado Livre

- Não encontrei API oficial que gere link de afiliado. Ferramentas que prometem isso [usam a sessão do navegador](https://afilitools.com.br/mercadolivre), o que as suas regras proíbem.
- A API geral existe, mas há [relatos de recusa ao consultar anúncios de outros vendedores](https://www.reclameaqui.com.br/mercado-livre/falha-na-integracao-com-api-do-mercado-livre-acesso-negado-a-endpoints-de-produtos-403-forbidden-mesmo-com-token-valido_L-AyrYBpkkRvbQB5/).

**Escolha:** só fluxo assistido. A API geral não entra no plano enquanto não houver uma permissão clara.

# 3. Arquitetura

```
painel (web) ──> api ──> PostgreSQL <── worker (vídeo)
                  │            ▲            │
                  │            │            └──> voz (Piper, local, sem internet)
                  └─ Redis ────┴── publicador ──> Meta / TikTok
                                   único com saída para a internet
```

Tudo continua no mesmo projeto e nos mesmos containers. Entram dois serviços, ambos opcionais: **voz** e **publicador**. Sem eles, o sistema funciona como hoje.

## Módulos novos na API

| Módulo | Função |
|---|---|
| `imports` | Fila de URLs e CSV, repetidos, campos pendentes |
| `conversions` | Assistente de link de afiliado e seu histórico |
| `connections` | Contas conectadas, OAuth, acessos cifrados |
| `publishing` | Pedidos de publicação, situação, tentativas, agenda |
| `studio` | Estilos, storyboard, versões de gancho |
| `overview` | Números do painel |

Mudam sem perder o que fazem: `products` (campos novos), `video` (transições, texto animado, voz), `content` (estilos e durações), `posts` (ligação com a publicação).

## Adaptadores

Mesmo desenho dos provedores de texto atuais. Cada um informa se está disponível e o motivo quando não está.

| Tipo | Ligado | Desligado, previsto |
|---|---|---|
| Texto | Modelos locais (atual) | Modelo de IA local; serviço externo |
| Voz | Piper; áudio enviado por você | Kokoro; serviço externo |
| Legendas | Pela duração da voz gerada | Reconhecimento de fala, para áudio gravado |
| Imagem e vídeo | Mídia sua | Bancos gratuitos; IA local; serviço externo |
| Links | Assistido | API da Shopee |
| Redes | Pacote ZIP (atual) | Instagram; TikTok rascunho; TikTok direto |

Adaptador pago exige três condições: credencial, chave de ativação no `.env` e confirmação no painel. Nenhum será escrito sem autorização.

## Banco

| Migração | Etapa | Conteúdo |
|---|---|---|
| 0007 | 9B | `import_batches`, `import_items`; em `products`: descrição, vendedor, avaliação, origem de cada campo |
| 0008 | 9C | `link_conversions` |
| 0009 | 9E | Estilo, estúdio e versões em `videos`; legendas em `video_jobs` |
| 0010 | 9D | `social_connections`, `oauth_attempts` |
| 0011 | 9F | `publications`, `publication_attempts`, `integration_settings` |

Regras de todas: só acrescentam; campo novo nasce vazio; ida e volta testadas sobre uma cópia da versão anterior. **Voltar atrás apaga os dados criados pela etapa**, então cada atualização começa com um backup.

# 4. Desenho por módulo

## Importação (9B)

1. Colar uma ou várias URLs, ou enviar CSV.
2. O sistema reconhece a loja, valida e extrai o identificador, **sem abrir a página**.
3. Prévia: novos, repetidos e inválidos, com o motivo.
4. Cada item mostra o que falta. Campo desconhecido aparece como **"Pendente"**, nunca com valor suposto.
5. Com nome e preço, vira produto.

Cada campo guarda de onde veio (você, CSV ou API) e quando foi verificado. A imagem do anúncio fica só como endereço de referência: usá-la exige cadastrá-la na mídia, com licença.

## Links assistidos (9C)

Botões **Copiar URL** e **Abrir portal oficial**, passo a passo e campo para **colar o link convertido**. O pedido fica aberto até o link chegar, e o histórico guarda as trocas. Em lote, você exporta a lista, converte no portal, se ele permitir, e cola de volta **na mesma ordem**; o sistema mostra os pares antes de gravar.

## Conexões (9D)

- Você cria o aplicativo na Meta e na TikTok. O segredo vai para o `.env`, **nunca para o chat**.
- O painel só mostra conta, validade e permissões, nunca o acesso.
- Acessos cifrados no banco, com chave fora dele. Backup do banco sozinho não os revela.
- Desconectar revoga na plataforma, quando ela permite, e apaga aqui.
- Situações: conectada, vence em breve, vencida, revogada, permissão faltando.

## Estúdio (9E)

Medição feita nesta sessão, só com processador (2 núcleos):

| Voz | Resultado |
|---|---|
| Piper, voz brasileira "cadu" | **20 s de fala gerados em 1 s**, 270 MB de memória, modelo de 63 MB |

A voz tem [licença CC0](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/COMMERCIAL_USE.md), que permite uso comercial. O programa Piper é GPL, por isso roda como serviço separado. **Não avaliei a naturalidade: ouça o exemplo.** A alternativa é o Kokoro, com [três vozes brasileiras, uma feminina](https://huggingface.co/hexgrad/Kokoro-82M/blame/main/VOICES.md), ainda não medida.

O que muda no vídeo:

| Hoje | Proposta |
|---|---|
| Corte seco | Transições variadas, no ritmo da fala |
| Aproximação leve | Movimentos em várias direções, recortes e detalhes da mesma foto |
| Texto parado | Texto com entrada animada e destaque de palavras |
| Legenda por estimativa | Legenda pela duração da voz, em trechos curtos |
| 3 modelos | Estilos combinados com modelos, cores e fontes |
| Duração livre | 15, 30, 45 e 60 s, com aviso quando o texto não couber |

Pela medição, a voz fala cerca de 2,3 palavras por segundo: 15 s comportam umas 35 palavras, e 60 s, umas 135.

| Estilo | Exigência |
|---|---|
| Benefícios, curiosidade, oferta, problema e solução, storytelling | Só fatos cadastrados. "Oferta" sem preço anterior comprovado não fala em desconto |
| Demonstração | Clipe seu do produto |
| Comparação | Dois produtos cadastrados, só com dados informados |
| Antes e depois | Comprovante anexado e confirmação; sem isso, bloqueado |
| Unboxing simulado | Aviso fixo na tela: "Simulação" |
| Apresentador virtual | **Fora do custo zero** por enquanto: depende de placa de vídeo e licença |

**Vídeo gerado por IA:** o [Wan 2.2 de 5B](https://localaimaster.com/blog/wan-vram-requirements-by-gpu) é livre, mas os guias divergem entre 8 e 24 GB de memória de vídeo. Depende do seu computador e de autorização para baixar.

**Bancos gratuitos de vídeo:** o [Pexels](https://www.pexels.com/terms-of-service/) permite uso comercial, mas os termos alertam que uso em promoção pode exigir outras autorizações. Além disso, cena genérica não pode parecer ser o produto. Fica desligado.

**Expectativa:** o resultado será mais dinâmico e com voz, mas a qualidade depende das suas imagens. De 3 a 6 clipes curtos do produto real rendem mais do que qualquer efeito.

## Publicação (9F)

`aprovado` → `confirmado por você` → `enviando` → `processando` → `publicado`, ou `falhou`, ou `resultado incerto`.

- A tela de confirmação mostra conta, vídeo, legenda e link. No TikTok, também a privacidade e as interações [informadas pela própria plataforma](https://developers.tiktok.com/docs/en/content-posting-api-reference-direct-post), sem opção pré-marcada.
- **Contra repetição:** uma publicação ativa por rascunho e conta, garantida pelo banco. Se a internet cair no meio, fica "resultado incerto" e o sistema consulta a plataforma. **Nunca reenvia sozinho.**
- Cada integração nasce **desligada**.
- **Agendamento:** feito pelo sistema, só para o Instagram e com autorização por publicação. Computador desligado na hora: não publica atrasado, avisa e espera você. No TikTok, só o envio manual.

## Painel (9F)

Cada número traz a etiqueta **Sistema** (contado aqui), **Plataforma** (lido por API), **Informado por você** ou **Estimado**. Nenhum total mistura etiquetas. Hoje não há estimativa nenhuma, e assim deve continuar por padrão.

# 5. Etapas

| Etapa | Entrega | Depende de você |
|---|---|---|
| **9B** | Backup do Windows com vídeos; depois, importação | Alguns links reais para conferir o formato |
| **9C** | Assistentes Shopee e Mercado Livre | Olhar os dois painéis de afiliado |
| **9E** | Estúdio de vídeo | Escolher a voz e enviar clipes próprios |
| **9D** | Conexões Instagram e TikTok | Criar os aplicativos; conta profissional |
| **9F** | Central, agenda e painel | Autorizar cada teste real |
| **9G** | Segurança, testes e documentação | Decidir sobre 2FA e FFmpeg |

Duas mudanças em relação ao seu plano:

1. **Backup antes de tudo.** As próximas etapas alteram o banco, e hoje o backup do Windows não inclui os vídeos.
2. **9E antes da 9D.** Você marcou o estúdio como prioritário, e ele não depende de terceiros. A criação dos aplicativos pode correr em paralelo.

Cifra, proteção contra repetição e testes entram em cada etapa, não só na 9G. A 9G faz a revisão final.

## Testes

- Plataformas simuladas por servidor local nos testes automáticos: sucesso, recusa, demora, queda no meio e resposta inesperada. **Isso não prova a conexão real.**
- Cada integração fica marcada como **"Não validada"** até um teste real autorizado por você.
- Toda etapa roda a suíte atual inteira, para provar que nada se perdeu.
- MP4: quadros, duração, som, sincronia entre voz e legenda, codificação e volume.

# 6. Custos e dependências

| Item | Custo | Observação |
|---|---|---|
| Aplicativos na Meta e na TikTok | Não encontrei cobrança | Pedem conta de desenvolvedor |
| Piper e voz | R$ 0 | Cerca de 260 MB a mais, somando programa e modelo |
| Domínio e hospedagem | **Pago, se um dia for preciso** | Só para login do Instagram sem Facebook, revisão da TikTok ou agenda com o computador desligado |
| IA externa de texto, voz ou vídeo | **Pago** | Desligado; não será feito sem autorização |

Pacotes novos previstos: `cryptography` e `httpx` (9D) e `piper-tts`, no serviço de voz (9E).

# 7. O que preciso de você

1. Aprovar este desenho e a ordem 9B → 9C → 9E → 9D → 9F → 9G.
2. Dizer se a voz do exemplo serve.
3. Informar o computador, para avaliar IA local.
4. Na Shopee: existe a opção "Open API" no painel de afiliados?
5. No Instagram: a conta é profissional e está ligada a uma Página do Facebook?
