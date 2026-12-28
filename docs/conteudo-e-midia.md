# Fábrica de conteúdo e biblioteca de mídia

## Como os textos são criados

Cada conteúdo pertence a um produto e tem gancho, roteiro, CTA, legenda e hashtags.

- **Modo manual:** escreva direto nos campos.
- **Modelos locais:** cinco modelos de roteiro, em dois tons, montados com frases prontas e os dados do produto. Não usam IA, internet nem credencial. "Gerar outras" traz novas combinações, e cada parte pode ser usada separadamente.

| Modelo | Precisa de |
|---|---|
| Apresentação rápida | nada além do produto |
| Uma característica por cena | 2 características |
| Perguntas e respostas | 1 característica |
| O que conferir antes de comprar | nada além do produto |
| Sequência de stories | nada além do produto |

O gerador recebe só nome, plataforma, categoria, características e preço. Comissão e observações internas não são repassadas. Toda legenda gerada avisa que há link de afiliado.

## Verificação de alegações

O sistema compara o texto com o cadastro do produto e aponta:

- experiência própria ("testei", "uso todo dia");
- depoimento ("clientes adoram", "mais vendido");
- afirmação sem apoio nas características ("o melhor", "original", "frete grátis");
- número que não está no cadastro, como um preço antigo;
- falta do aviso de publicidade.

Texto **gerado** com alerta é descartado, seja qual for o provedor. No texto que **você** escreve, o alerta impede salvar até que você corrija ou declare que é verdade e pode comprovar; a declaração fica registrada na versão.

A verificação procura expressões conhecidas em `apps/api/app/modules/content/claims.py`. Ela **não entende o sentido** do texto: pode deixar passar uma afirmação escrita de outro jeito ou alertar sem motivo. Leia sempre antes de publicar.

## Versões

Salvar uma alteração cria uma versão nova. Restaurar uma antiga também cria uma versão nova, e nenhuma é apagada: a aplicação não tem permissão no banco para alterá-las. Se o conteúdo mudou em outra aba, o sistema recusa salvar por cima.

## Trocar ou acrescentar um provedor de IA

1. Crie uma classe com `key`, `label`, `models()` e `generate()`, conforme `ContentProvider` em `apps/api/app/modules/content/providers/base.py`.
2. Registre-a em `providers/registry.py`.

As telas, a validação e a verificação de alegações valem para o provedor novo sem outras mudanças. Nenhum provedor externo está incluído.

## Biblioteca de mídia

| Tipo | Formatos | Limite |
|---|---|---|
| Imagem | JPEG, PNG, WebP, HEIC (iPhone) | 50 MB e 50 megapixels |
| Vídeo | MP4, MOV, WebM | 50 MB |
| Áudio | MP3, WAV, M4A | 50 MB |

- O tipo é descoberto pelo conteúdo do arquivo, não pelo nome.
- Fotos grandes são reduzidas para até 4.096 pixels no lado maior, e HEIC vira JPEG. O arquivo original não é guardado.
- Origem, licença e confirmação do direito de uso são obrigatórias. CC BY exige crédito ao autor. Licenças que proíbem uso comercial não estão na lista.
- Uma mídia pode ter vários produtos. Licença vencida é sinalizada e deixa de contar na pontuação.
- Imagens são regravadas sem metadados. **Vídeos e áudios são guardados como vieram**, com metadados que podem incluir localização. Os vídeos gerados pelo sistema não levam esses metadados. No envio, o sistema mede a duração e recusa arquivos sem faixa de vídeo ou de áudio. MOV pode não tocar em todos os navegadores.
- Os arquivos ficam no banco de dados. A cópia de segurança com `pg_dump` já os inclui e cresce com eles.

### Comprovante da licença

Na página da mídia, envie um PDF ou imagem de até 5 MB: recibo, contrato ou captura da página da licença. Mudar origem, fonte, licença, crédito ou validade exige um comprovante novo; os antigos não são apagados. O sistema guarda o documento, mas **não confere a autenticidade**. Obra própria, com origem "Produção própria" e licença "Direitos próprios", vale pela sua declaração.

As imagens enviadas na Etapa 2 foram transferidas para a biblioteca. O endereço `/api/v1/products/{id}/images` deixou de existir; use `/api/v1/media`.
