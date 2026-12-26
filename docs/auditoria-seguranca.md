# Relatório de auditoria e preparação para produção

**Este é o retrato da Etapa 7.** O que mudou desde então está em [etapa-9g-seguranca-e-testes.md](etapa-9g-seguranca-e-testes.md).

Etapa 7, 26/12/2026. Tudo foi testado localmente. Nenhuma VPS, domínio, serviço ou conta externa foi usado, e nada foi implantado.

**Conclusão:** as falhas graves encontradas foram corrigidas e testadas. O sistema está pronto para uma implantação de teste por uma pessoa, desde que os riscos abaixo sejam aceitos e exista cópia dos backups fora da VPS.

## Falhas encontradas e corrigidas

| Gravidade | Falha | Correção |
|---|---|---|
| Alta | Pillow 12.3.0, que lê as imagens enviadas, com 43 avisos de segurança | Pillow 13.0.0 |
| Alta | Sem login, era possível enviar corpos sem limite de tamanho (`chunked`) e ocupar memória ou disco | Os bytes são contados durante a leitura |
| Alta | Qualquer cookie inventado liberava envios de até 51 MB | O limite maior só vale com sessão válida |
| Alta | O frontend só tinha modo de desenvolvimento, impróprio para a internet | Imagem de produção compilada, sem npm nem código-fonte |
| Média | Atrás de um proxy, todos os visitantes dividiam o mesmo limite de login | O IP real vem do Nginx, e só dele; valor forjado é descartado. IPv6 conta por bloco /64 |
| Média | Muitos logins simultâneos podiam esgotar a memória (64 MB cada) | No máximo 4 verificações de senha ao mesmo tempo por processo |
| Média | Sem política de conteúdo (CSP) contra scripts injetados | CSP com código único por página |
| Média | Sem backup automático nem restauração | Scripts com cifragem, conferência e restauração segura |
| Baixa | Cookie sem o prefixo `__Host-` | Ativo quando há HTTPS |
| Baixa | Produção aceitava endereço `http://` e senhas curtas | A API se recusa a iniciar |
| Baixa | Vídeo com quadros gigantes podia consumir memória no FFmpeg | Limite de 25 milhões de pixels por quadro |
| Baixa | `pip`, `npm` e `uv` iam para as imagens finais, com falhas conhecidas | Removidos |
| Baixa | O painel pré-carregava todas as telas a cada página, o que esgotaria o limite de acessos | Pré-carregamento desligado |

O ensaio de atualização também revelou um erro no próprio script novo: arquivos baixados ficavam ilegíveis para os containers. Foi corrigido e testado antes da entrega.

## O que foi revisado e estava correto

- **Autenticação**: Argon2id, sessão no servidor com token de 256 bits guardado só como SHA-256, respostas iguais para senha errada e e-mail inexistente, saída e troca de senha com efeito imediato.
- **Autorização**: toda rota de administração exige login e toda escrita recusa outra origem. Os testes percorrem a lista de rotas, então uma rota nova sem proteção é detectada.
- **Uploads**: tipo decidido pelo conteúdo, imagem regravada, nome original ignorado, arquivos servidos com `nosniff` e `sandbox`. SVG, HTML, listas `m3u`, executáveis e arquivos disfarçados são recusados.
- **Banco**: consultas parametrizadas; a API usa um papel que não altera a estrutura nem apaga dados protegidos.
- **Segredos**: nenhuma senha real, chave ou `.env` no histórico do Git. As senhas de teste são fictícias.
- **Logs**: não há senha nem token. O registro de acessos do Nginx grava IP, data, caminho e resultado, sem os termos de pesquisa; eles só podem aparecer em linhas de erro.
- **Dependências**: 0 avisos no `npm audit` e, depois da correção, nenhum aviso alto ou crítico nos pacotes Python e Node das imagens.

## Testes executados

| Teste | Resultado |
|---|---|
| API, unitários e de integração | 481 passaram; 99% das linhas cobertas |
| Frontend, unitários, tipos, lint e build | 7 passaram; sem erros |
| Navegador contra a produção local em HTTPS | 92 verificações, sem falha e sem violação de CSP |
| Certificado: emissão, renovação e falha, com servidor ACME local (Pebble) | passou; a renovação não derruba o site |
| TLS 1.1, acesso pelo IP, domínio desconhecido, `/.env`, `/docs` | recusados |
| Isolamento: disco somente leitura, sem privilégios e sem acesso à internet | confirmado em `api`, `worker` e `web` |
| Backup, destruição dos volumes e restauração em instalação limpa | 18 tabelas, permissões e vídeo idênticos, em 23 s |
| Backup adulterado | recusado, sem alterar os dados |
| Atualização normal, versão que não sobe e versão que apaga dados | dados preservados ou recuperados pelo procedimento |
| Queda de todos os containers | voltaram com os mesmos dados |
| Scripts (`shellcheck`) e `nginx -t` | sem avisos |

## Limitações

- **Não testado em servidor real**: Ubuntu, `ufw`, SSH, `cron`, DNS e o Let's Encrypt verdadeiro só poderão ser confirmados na implantação. Também não houve teste de carga nem invasão feita por terceiros.
- **Medição em máquina de 4 processadores**: com tudo parado, os containers usaram cerca de 600 MB. Um vídeo curto levou 42 s com o limite de 1,5 processador; em VPS simples pode demorar mais.
- **Um administrador e um servidor**: não há alta disponibilidade. Atualizações e restaurações tiram o site do ar por alguns segundos.
- **Perda de até 24 horas**: é o intervalo entre backups. Rode `backup.sh` antes de mudanças importantes.
- **Buscadores bloqueados**: a página pública sai com `noindex`, como nas etapas anteriores. Liberar é decisão sua.
- **Levar os dados do computador para a VPS** não tem script pronto. A instalação começa vazia.

## Riscos que continuam

| Risco | Gravidade | O que fazer |
|---|---|---|
| **Backup só na VPS**: perda do servidor apaga tudo | Alta | Copiar para fora toda semana |
| **FFmpeg 7.0.2**, embutido em um pacote Python, não recebe correções do sistema nem aparece nas auditorias | Média | Contido: só o administrador envia arquivos, formato imposto, sem internet e sem privilégios. Trocar pelo do Debian é recomendado; a rede deste ambiente impediu testar |
| **Sem segundo fator (2FA)** | Média | Senha longa e exclusiva. É a melhor próxima melhoria |
| **Avisos em imagens de terceiros**: o Trivy mostra falhas altas no `busybox` das imagens oficiais, no `gosu` do PostgreSQL e em pacotes do Debian ainda sem correção | Baixa | Componentes sem exposição direta à internet. Construir com `--pull` e atualizar todo mês |
| **Bloqueio de login**: quem souber o seu e-mail pode errar a senha de propósito e travar o login por 15 minutos | Baixa | Não divulgar o e-mail usado |
| **Senhas no servidor**: quem for `root` na VPS lê o `.env.production` | Baixa | Proteger o SSH, conforme o guia |
| **Queda sem aviso**: a verificação diária só grava em arquivo | Média | Usar um monitor externo |
| **Ataque de grande volume (DDoS)**: os limites do Nginx não bastam | Baixa | Proteção do provedor, se um dia for necessária |

### Fora do código

- **LGPD**: o registro de acessos guarda IPs. Antes de divulgar a página, publique um aviso de privacidade. Vale uma orientação jurídica.
- **Regras dos programas**: confirme com Shopee e Mercado Livre se o seu cadastro permite divulgar os links nesse domínio.
- **Repositório público e sem licença**: qualquer pessoa lê o código, mas não há permissão formal de uso. Torná-lo privado exigirá uma chave de acesso na VPS.

## Custos potenciais

Nada foi contratado. Os valores vêm de comparativos consultados em dezembro de 2026, mudam com frequência e não incluem impostos nem câmbio. **Confirme no site oficial antes de contratar.**

| Item | Estimativa | Fonte |
|---|---|---|
| VPS Hostinger KVM 2 (2 vCPU, 8 GB) | US$ 8,99/mês na entrada; US$ 14,99 na renovação | [CloudCompare](https://cloudcompare.zone/en/guides/hostinger-vps-review), [Web Hosting Training](https://webhosttraining.com/hostinger-vps/) |
| VPS Hetzner CX23 (2 vCPU, 4 GB, Europa) | cerca de € 5,99/mês | [HostingSift](https://hostingsift.com/blog/vps-price-increases-2026-who-raised-who-held) |
| VPS DigitalOcean (2 vCPU, 4 GB) | cerca de US$ 24/mês | [Devshot](https://devshot.co/blog/digitalocean-vs-hetzner) |
| Domínio `.com.br` | R$ 40/ano | [Teletime](https://teletime.com.br/14/10/2026/br-6-milhoes/) |
| Certificado HTTPS | gratuito | [Let's Encrypt](https://letsencrypt.org/) |
| Programas usados | gratuitos | |
| Armazenamento externo do backup | zero, se for o seu computador | |

Servidor na Europa costuma ser mais barato, mas responde mais devagar a visitantes no Brasil.

## Para implantar

O passo a passo está em [producao.md](producao.md). Em resumo:

1. Contratar a VPS e o domínio, e proteger o servidor.
2. Instalar o Docker, baixar o projeto e rodar `gerar-env.sh`.
3. Subir com certificado provisório e criar o administrador.
4. Emitir o certificado e agendar backup, renovação e verificação.
5. Rodar `verificar.sh`, fazer um backup, copiá-lo para fora e testar a restauração **antes** de cadastrar dados reais.

### Decisões necessárias antes

- Aprovar os riscos acima, em especial a falta de 2FA e o FFmpeg atual.
- Escolher provedor, localização do servidor e domínio.
- Decidir onde ficará a cópia externa dos backups.
- Decidir se a página pode aparecer nos buscadores.
