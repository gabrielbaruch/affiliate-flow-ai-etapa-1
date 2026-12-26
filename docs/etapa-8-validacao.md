# Etapa 8: validação operacional e segurança

**Este é o retrato da Etapa 8.** Vários itens já foram resolvidos; veja [etapa-9g-seguranca-e-testes.md](etapa-9g-seguranca-e-testes.md).

26/12/2026. Só auditoria, testes e propostas. **Nenhum código, dependência ou configuração do sistema mudou.** Nada foi implantado, contratado ou apagado.

**Conclusão:** o fluxo completo funciona e o banco volta idêntico do backup. **Ainda não é possível afirmar que o sistema é compatível com Windows**: nenhum computador Windows estava acessível. O que dava para simular passou; o resto depende do [roteiro de validação](validacao-windows.md), que você roda na sua máquina.

Documentos desta etapa: [roteiro Windows](validacao-windows.md), [propostas de 2FA e FFmpeg](propostas-2fa-e-ffmpeg.md) e [minuta do aviso de privacidade](aviso-de-privacidade-minuta.md).

## Quadro final

### Concluído

| Item | Situação | Problema encontrado | Risco | Correção necessária | Teste de aprovação |
|---|---|---|---|---|---|
| Segredos no repositório | Limpo nos 5 commits | Nenhum. Há só senhas fictícias de teste | Baixo | Nenhuma | Busca por chaves, tokens e `.env` em todo o histórico: 0 reais |
| Proteção dos arquivos de configuração | Correta | Nenhum | Baixo | Nenhuma | `.env`, `.env.production`, dumps e pacotes cifrados ignorados pelo Git |
| Fluxo funcional, passos 1 a 15 | Passou | Nenhum | Baixo | Nenhuma | 25 verificações na interface, 0 falhas, com dados "TESTE" |
| Backup e restauração do banco (passo 16) | Passou | Os vídeos ficam de fora; ver Pendente | Baixo | Nenhuma, para o banco | Todas as tabelas e permissões idênticas após apagar os volumes de teste |
| Proteção de endpoints | Correta | Nenhum | Baixo | Nenhuma | O teste percorre todas as rotas: só saúde, login, saída e página pública abrem sem sessão |

### Pendente

| Item | Situação | Problema encontrado | Risco | Correção necessária | Teste de aprovação |
|---|---|---|---|---|---|
| Vídeos no backup do Windows | Falta | O guia copia só o banco. Depois de restaurar em outra máquina, o painel lista o vídeo, mas o MP4 não existe | **Alto** | Script de backup para Windows com banco e vídeos. Até lá, usar os comandos do roteiro | Apagar, restaurar e baixar o mesmo MP4 |
| Backup do Windows sem cifra e manual | Falta | `backup.dump` contém tudo, legível. Os scripts cifrados só rodam em Linux | Médio | O mesmo script, com cifra e agendamento | Arquivo não abre sem a senha |
| Uso diário em modo de desenvolvimento | Funciona | O frontend usou cerca de 30% de um processador e 460 MB parado, porque procura alterações nos arquivos | Médio | Modo local compilado, sem recarga automática | Uso de processador perto de zero em repouso |
| Logs locais sem limite | Falta | O Compose local não limita o tamanho dos logs | Baixo | Rotação, como já existe na produção | Tamanho máximo respeitado |
| Imagens locais sem versão exata | Falta | `postgres:17-alpine` e `redis:8-alpine` mudam sozinhas ao baixar de novo | Baixo | Fixar como na produção | Mesma versão em duas instalações |
| Portas reservadas pelo Windows | Falta no guia | O Windows pode reservar as portas 3000 ou 8000 mesmo sem programa aberto | Médio | Acrescentar ao guia; solução já está no roteiro | Subir com `WEB_PORT` alterada |
| Retenção de logs | Sem prazo | A produção limita por tamanho (50 MB por serviço), não por tempo | Médio | Definir prazo e aplicar | Registro mais antigo dentro do prazo |

### Bloqueado

| Item | Situação | Problema encontrado | Risco | Correção necessária | Teste de aprovação |
|---|---|---|---|---|---|
| Compatibilidade real com Windows | Não confirmada | Nenhum computador Windows conectado a esta sessão | **Alto** para uso real | Rodar o [roteiro](validacao-windows.md) | Todos os itens marcados |
| Pillow 13.0.0, CVE-2026-137940 | Sem correção publicada | Falha ao dividir imagens com `ImageMath` | Baixo: o sistema não usa essa função nem aceita TIFF | Atualizar quando a 13.1.0 sair no PyPI | `pip-audit` sem avisos e suíte completa |
| Leitura integral dos termos oficiais | Não feita | A rede desta sessão bloqueia os sites da Shopee, do Mercado Livre, do Docker e do FFmpeg | Médio | Você ler e confirmar as perguntas abaixo | Respostas anotadas com data |

### Dependente de autorização

| Item | Situação | Problema encontrado | Risco | Correção necessária | Teste de aprovação |
|---|---|---|---|---|---|
| 2FA (TOTP) | Proposta pronta | Só a senha protege o painel | Médio no computador; **alto** na internet | [Proposta](propostas-2fa-e-ffmpeg.md) | 14 testes listados nela |
| FFmpeg 7.0.2 | Proposta pronta | Versão de 2024, fora da lista de versões atuais | Médio | Trocar pelo 9.0, já ensaiado em cópia | 104 testes, já passaram na cópia |
| Repositório **público** | Confirmado | Qualquer pessoa lê o código e estes relatórios | Médio | Torná-lo privado | GitHub mostra "Private" |
| E-mail pessoal no histórico | Confirmado | O primeiro commit, criado no GitHub, mostra o seu e-mail como autor | Baixo | Ativar o e-mail privado no GitHub. Apagar do histórico exige reescrevê-lo | Novos commits sem o e-mail |
| Alertas do Dependabot | Correções automáticas desligadas | Não pude confirmar se os avisos de novas falhas estão ligados | Médio | Ligar os alertas nas configurações do repositório | Alerta visível na aba Security |

### Dependente de serviço externo

| Item | Situação | Problema encontrado | Risco | Correção necessária | Teste de aprovação |
|---|---|---|---|---|---|
| Aprovação do site pela Shopee | Não confirmada | A mídia do afiliado pode precisar de aprovação | **Alto**: perda de comissão ou da conta | Cadastrar o domínio e guardar a resposta | Aprovação por escrito |
| Aprovação do site pelo Mercado Livre | Não confirmada | O site precisa ser informado no cadastro | **Alto** | Idem | Idem |
| Aviso de privacidade | Minuta | Falta identificação, contato, prazos e revisão jurídica | Alto se publicar sem ele | Preencher e revisar | Página acessível antes do primeiro visitante |
| VPS, domínio e monitoramento | Não contratados | Nenhum | Nenhum enquanto o uso for local | Decisão futura | [Guia de produção](producao.md) |

## Fase 1: repositório

- 290 arquivos: `apps/api`, `apps/web`, `infra`, `scripts`, `docs` e três arquivos do Compose. Nada foi removido.
- GitHub: **público**, sem licença, sem cópias (forks). A busca de segredos do GitHub e o bloqueio de envio de segredos estão ligados.
- `npm audit`: 0 avisos. Têm versão maior disponível, sem urgência: `eslint`, `typescript` e `@types/node`, usados só no desenvolvimento.
- `pip-audit`: 1 aviso, o do Pillow, publicado depois da Etapa 7.
- `imageio-ffmpeg` está na 0.6.0 e existe a 0.8.2. A trava de versão do projeto escondia isso na checagem da Etapa 7.

## Fase 2: Windows

Tudo roda em containers Linux, dentro do WSL 2. O Windows em si só afeta a instalação, os arquivos da pasta do projeto, as portas, os scripts `.ps1` e o que você baixa.

| Item | Resultado aqui | Falta confirmar no Windows |
|---|---|---|
| Docker Desktop e Compose | Arquivo válido; pilha subiu a partir do ZIP | Instalação, WSL 2, virtualização e inicialização automática |
| PostgreSQL | Dados em volume, não na pasta do Windows; sobreviveu a queda brusca | Desligar o Windows com o sistema no ar |
| Redis e Celery | Voltaram após queda; tarefa interrompida é recuperada | Suspender e retomar o computador |
| FastAPI e Next.js | Sobem e recarregam arquivos por consulta periódica | Consumo de processador e tempo de carga |
| FFmpeg | Binário Linux dentro do container; o Windows não interfere | Tempo de renderização |
| Armazenamento de mídia | Fotos e clipes no banco; MP4 em volume | Espaço em disco: o WSL cresce e não encolhe sozinho |
| Caminhos | Maior caminho com 60 caracteres; sem nomes proibidos. Funcionou em pasta com espaço e acento | Caminho real; evitar OneDrive |
| UTF-8 | Todos os arquivos válidos. `.env` com quebra de linha do Windows ou BOM funciona. **`.env` salvo em UTF-16 falha** | Bloco de Notas e Excel |
| CSV e ZIP | CSV com BOM e `;`; nomes do ZIP válidos | Abrir no Excel e extrair no Explorador |
| Scripts PowerShell | Sintaxe correta e execução certa no PowerShell 7.4 em Linux | **Windows PowerShell 5.1**, que é outro programa |
| Permissões | `.env` nasce com a permissão da pasta | Pasta que só o seu usuário acesse |
| Inicialização | 35 s na primeira subida com imagens de base já baixadas; 27 s nas seguintes; parada em 3 s | Tempos reais |
| Porta ocupada | O Docker recusa com mensagem clara e volta depois | Portas reservadas pelo Windows |

## Fase 3: teste de ponta a ponta

Feito na interface, sobre uma instalação criada pelo ZIP e pelo `setup.ps1`. **Todos os números são fictícios** e foram apagados no fim.

| Passo | Resultado |
|---|---|
| 1. Login | Painel fechado sem login; entrada correta |
| 2 e 3. Produto e link | Cadastrados |
| 4. Classificação comercial | Sem comissão, sem nota; com 10%, mostra a conta |
| 5. Roteiro | Gerado por modelo local |
| 6. Mídia | Foto, clipe e áudio próprios |
| 7 e 8. Vídeo | MP4 H.264, 1080 × 1920, 30 quadros/s, 18 s de imagem e de som |
| 9 e 10. Rascunhos | TikTok e Instagram; exportação só após aprovar |
| 11. Pacote | ZIP íntegro, 10 arquivos |
| 12. Página pública | Só local; publicidade identificada; sem cookie para o visitante |
| 13 e 14. Cliques, vendas e comissões | Venda sem evidência é recusada |
| 15. Relatório | CSV confere com o registrado |
| 16. Backup e restauração | Banco idêntico; **MP4 não incluído** |

O sistema **não mede cliques sozinho**: os números são digitados ou importados por você.

## Fase 6: privacidade

| Dado | Onde fica | Prazo hoje |
|---|---|---|
| IP, data, página e resultado do acesso | Log do Nginx, só na produção | Por tamanho, 50 MB |
| Nome e versão do navegador, página de origem | Não são registrados | |
| IP nas tentativas de login | Log da API e contador no Redis | Log por tamanho; contador, 15 minutos |
| Cookies do visitante | Nenhum | |
| Cookie do administrador | 1, essencial, ilegível para scripts | 12 h, ou 60 min sem uso |
| E-mail e senha do administrador | Banco; senha só como Argon2id | Enquanto existir a conta |
| Histórico, resultados e evidências | Banco | Sem prazo |
| Backups | Cifrados na VPS; **sem cifra no Windows** | 14 cópias na VPS |

Pontos de atenção:

- **Não escreva nome, telefone ou endereço de compradores** no campo de evidência. Use só o número do relatório.
- O Marco Civil, art. 15, manda guardar registros de acesso por 6 meses, sob sigilo, para provedor que seja pessoa jurídica com fins econômicos ([texto](https://modeloinicial.com.br/lei/27460/marco-civil-internet/art-15)). Se você tiver CNPJ, a retenção por tamanho pode não bastar. **Confirme com um advogado.**
- Agente de pequeno porte pode dispensar o encarregado de dados, mas precisa de um canal de contato ([Resolução CD/ANPD 2/2022](https://www.normasbrasil.com.br/norma/resolucao-2-2022_426801.html)).

## Links de afiliado: o que confirmar

Abaixo está o que a busca mostrou. **Não li os termos completos e nenhuma autorização está confirmada.**

| Tema | Indício encontrado | Pergunta a confirmar |
|---|---|---|
| Shopee, site próprio | Sites podem ser mídia de afiliado [mediante aprovação](https://help.shopee.com.br/portal/10/article/124094-Programa-de-Afiliados-Shopee-Termos-e-Condi%C3%A7%C3%B5es) | Meu domínio está aprovado? |
| Shopee, publicidade | Conteúdo com comissão [deve ser identificado](https://help.shopee.com.br/portal/10/article/196794-Identifica%C3%A7%C3%A3o-de-Conte%C3%BAdo-Publicit%C3%A1rio:-Guia-CONAR-2026-para-Influenciadores-e-Afiliados) | O texto da minha página atende? |
| Shopee junto com outra loja | O programa de divulgação do vendedor [veda links para outras lojas](https://help.shopee.com.br/portal/4/article/76443-%5BPol%C3%ADticas%5D-Programa-de-Marketing-de-Divulga%C3%A7%C3%A3o-do-Vendedor-Participante---Termos-e-Condi%C3%A7%C3%B5es) | A regra vale para mim? **A página do sistema mistura Shopee e Mercado Livre** |
| Mercado Livre, site próprio | Só valem redes, sites e blogs públicos [informados no cadastro](https://www.mercadolivre.com.br/l/primeiros-passos-perguntas-frequentes-para-afiliados) | Meu domínio foi informado e aceito? |
| Mercado Livre, regras | [Termos oficiais](https://www.mercadolivre.com.br/ajuda/30228) | Fotos do anúncio, preço e nome da marca são permitidos? |
| Anúncios pagos | Guias citam proibição em buscadores, nos dois programas | O que é aceito hoje? |

O sistema já ajuda: identifica a publicidade, mostra o destino por extenso, não redireciona sozinho, não encurta links e só aceita imagem que você declare autorizada. Reportagens indicam que o CONAR trata link de afiliado [como publicidade](https://www.uai.com.br/networking-e-negocios/2026/09/23/ganha-comissao-com-link-de-afiliado-para-o-conar-isso-ja-e-publicidade/) desde 2026.

## Ordem sugerida

1. Você roda o [roteiro no Windows](validacao-windows.md) e me conta o resultado.
2. Autoriza o script de backup para Windows, com vídeos e cifra. **Faça isso antes de cadastrar dados reais.**
3. Autoriza a troca do FFmpeg.
4. Autoriza o 2FA.
5. Decide sobre o repositório privado e confirma os termos dos programas.
