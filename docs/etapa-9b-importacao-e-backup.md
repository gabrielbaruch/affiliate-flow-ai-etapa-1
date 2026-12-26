# Etapa 9B: cópia de segurança e importação

Segue a [arquitetura da Etapa 9](etapa-9a-arquitetura.md). Nada aqui usa serviço externo, chave ou conta.

## O que entrou

- **Cópia de segurança no Windows**: `scripts/backup.ps1` e `scripts/restaurar.ps1` juntam banco e vídeos em um arquivo cifrado. Uso em [instalacao-windows.md](instalacao-windows.md).
- **Importação de produtos e links**: colar endereços ou enviar CSV, prévia, fila com pendências e cadastro. Uso em [produtos-e-links.md](produtos-e-links.md).
- **Dados do anúncio no produto**: descrição, vendedor, avaliação, endereço da imagem, e a origem e a data de cada dado.

## Banco: migração 0007

Só acrescenta: cinco colunas em `products` e as tabelas `import_batches` e `import_items`. Nenhum produto existente é alterado. A aplicação não tem permissão de apagar linhas das tabelas novas.

## Plano de volta

A volta **remove a fila de importação e os campos novos dos produtos**. Produtos, links, mídias, vídeos e resultados continuam. Faça uma cópia de segurança antes. Na pasta nova, um comando por vez:

```powershell
docker compose stop web api worker
```

```powershell
docker compose run --rm migrate alembic downgrade 0006
```

Depois, na pasta da versão anterior:

```powershell
docker compose up -d --build --wait
```

## Como a cópia é cifrada

AES-256 com chave derivada da senha por PBKDF2 (600 mil repetições), pelo `openssl` que já vem na imagem da API. A senha passa do PowerShell ao contêiner pela entrada padrão, sem aparecer em argumento, variável do Docker ou arquivo. Dentro do pacote há a soma de verificação de cada arquivo, conferida ao gravar e antes de restaurar. Durante a operação, o conteúdo aberto fica em um volume temporário do Docker, que é esvaziado no fim.

## Limitações

- Os scripts foram testados com o PowerShell 7.4 em Linux, contra uma instalação simulada. **Falta confirmar no Windows PowerShell 5.1.**
- O reconhecimento de endereços segue os formatos documentados. Falta conferir com links reais das contas.
- Nome, preço, comissão e os demais dados não são buscados. Não há conexão oficial com a Shopee nem com o Mercado Livre nesta etapa.
- Na importação, dois links de afiliado para o mesmo anúncio na mesma lista contam como repetidos. O segundo pode ser acrescentado na página do produto.
- A cópia de segurança é manual; não há agendamento no Windows.
