# Etapa 9E: estúdio de vídeo

Uso do editor, limites e tarefas em [videos.md](videos.md).

## Como usar

1. **Vídeos > Abrir estúdio** e escolha o produto. A tela mostra o que há no cadastro e o que falta.
2. Escolha o estilo, a duração máxima, a voz e quantas versões quer.
3. **Montar vídeo.** O sistema escreve o roteiro, divide em cenas, escolhe as mídias e abre no editor.
4. Revise, gere a prévia e exporte o MP4. Nada é publicado.

O roteiro usa frases prontas preenchidas com o cadastro. Não há modelo de linguagem escrevendo: nada é inventado, e a variedade vem dos cinco ganchos de cada estilo e do que você editar.

| Estilo | Precisa de |
|---|---|
| Lista de benefícios, Curiosidade, História | Características no cadastro |
| Oferta | Preço no cadastro, para mostrá-lo |
| Problema e solução | Uma situação comum, escrita por você |
| Demonstração | Um vídeo seu do produto |
| Comparação | Outro produto cadastrado; usa só os dados dos dois |
| Antes e depois | Dois registros com comprovante, a explicação de como foram feitos e a sua confirmação |
| Abertura de caixa simulada | O aviso "Simulação" fica na tela e não pode ser retirado |

**Duração.** Com a voz ligada, a fala define o tempo de cada cena. A duração escolhida é o máximo: com pouco cadastro, o vídeo sai mais curto, porque o sistema não enche o tempo com frases vazias.

**Versões.** Cada versão (A, B, C…) é um vídeo próprio com outro gancho. "Criar versão com outro gancho" mantém as suas edições no resto. O limite é de 10.

## Recursos

| Função | Em uso | Custo |
|---|---|---|
| Texto | Modelos locais | R$ 0 |
| Narração | Piper, vozes Cadu e Jeff, no computador e sem internet | R$ 0 |
| Legendas | Tempo de cada palavra, medido na própria voz | R$ 0 |
| Edição | FFmpeg, no computador | R$ 0 |
| Efeito de passagem | Ruído gerado pelo FFmpeg, sem licença de terceiros | R$ 0 |
| Trilha | Só a sua, com comprovante de licença | conforme a licença |
| Imagem e vídeo por IA, apresentador virtual | **Desligados, sem código** | exigem placa de vídeo ou serviço pago |

A voz fica em um serviço separado, `voz`, sem saída para a internet. Se ele parar, o resto do sistema continua. O código é GPL-3.0-or-later por causa do Piper; veja [apps/voz/README.md](../apps/voz/README.md). As falas prontas ficam no volume `voz_cache`, com até 200 MB, e podem ser refeitas; por isso não entram na cópia de segurança.

## Banco: migração 0009

Acrescenta a `videos` o estilo, os dados do estúdio e o grupo de versões, e a `video_jobs` as legendas com tempo. Vídeos antigos continuam iguais.

## Plano de volta

Os vídeos e os MP4 prontos continuam. Os feitos no estúdio **perdem a voz do sistema**, os movimentos, as passagens, o aviso "Simulação" e a ligação entre versões; os visuais Impacto e Noite viram Tela cheia. Faça uma cópia de segurança antes. Na pasta da 9E, um comando por vez:

```powershell
docker compose stop web api worker
```

```powershell
docker compose rm -sf voz
```

```powershell
docker compose run --rm migrate alembic downgrade 0008
```

Depois, na pasta da 9C:

```powershell
docker compose up -d --build --wait
```

## Limitações

- As duas vozes são masculinas e soam sintéticas. Palavras em inglês podem sair com sotaque ou erradas: escreva como se fala na legenda, ou use um áudio seu.
- O resultado depende das mídias. Fotos com movimento ajudam, mas um clipe real do produto faz mais diferença.
- "Problema e solução" e os textos editados por você passam pela revisão automática, que aponta trechos suspeitos mas não prova que algo é verdade.
- Redes sociais podem exigir aviso de voz sintética ou conteúdo por IA. A regra atual de cada uma não foi conferida nesta etapa: confira antes de publicar.
- Exportar em 1080 × 1920 leva mais que a duração do vídeo: 28 segundos levaram cerca de 1 minuto em um ambiente de teste com 4 núcleos. A opção 720 × 1280 é mais leve.
