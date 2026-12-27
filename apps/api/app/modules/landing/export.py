"""A página pública em arquivos prontos, para uma hospedagem sem servidor.

O texto e a ordem seguem apps/web/src/modules/landing/storefront.tsx: mude os dois juntos.
"""

import tempfile
from datetime import datetime, time, timedelta
from html import escape
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from sqlalchemy.orm import Session

from app.core.clock import BRASILIA, local_date, today
from app.core.errors import ConflictError
from app.core.package import Package
from app.modules.landing import service
from app.modules.landing.schemas import PublicItem
from app.modules.media.models import MediaAsset
from app.modules.media.service import read_file
from app.modules.platforms.rules import Platform
from app.modules.products.scoring import FRESH_DAYS

STATIC = Path(__file__).parent / "site"
EXTENSIONS = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
ARTICLE = {Platform.SHOPEE: "a", Platform.MERCADO_LIVRE: "o"}

DISCLOSURE = (
    '<p class="store-disclosure"><strong>Publicidade.</strong> Os links desta página são de'
    " afiliado: se você comprar por eles, quem mantém a página pode receber comissão da loja.</p>"
)
SEE_PRICE = "Veja o preço no anúncio."
NOT_FOUND = """<main class="store">
<h1>Página não disponível</h1>
<p>Este endereço não existe ou saiu do ar.</p>
<p><a href="/">Ver todos os produtos</a></p>
</main>"""


def _document(title: str, description: str, body: str, root: str) -> str:
    meta = f'<meta name="description" content="{escape(description)}">\n' if description else ""
    return f"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>{escape(title)}</title>
{meta}<link rel="stylesheet" href="{root}site.css">
<script src="{root}site.js" defer></script>
</head>
<body>
{body}
</body>
</html>
"""


def _paragraph(text: str, css: str) -> str:
    return f'<p class="{css}">{escape(text)}</p>\n' if text else ""


def _price(item: PublicItem) -> str:
    if item.price is None or item.price_checked_at is None:
        return f'<p class="store-note">{SEE_PRICE}</p>\n'
    value = f"{item.price:,.2f}".translate(str.maketrans(",.", ".,"))
    until = (item.price_checked_at + timedelta(days=FRESH_DAYS)).isoformat()
    return (
        f'<p class="store-price" data-until="{until}"><strong>R$&nbsp;{value}</strong> '
        f'<span class="store-note">conferido em {local_date(item.price_checked_at):%d/%m/%Y},'
        " pode ter mudado</span></p>\n"
        f'<p class="store-note" data-after="{until}" hidden>{SEE_PRICE}</p>\n'
    )


def _image(item: PublicItem, media: MediaAsset | None, src: str, *, large: bool) -> str:
    if media is None:
        return ""
    until = ""
    if media.license_expires_on:
        # A licença vale até o fim do último dia.
        end = datetime.combine(media.license_expires_on + timedelta(days=1), time(), BRASILIA)
        until = f' data-until="{end.isoformat()}"'
    loading = "eager" if large else "lazy"
    return f'<img src="{src}" alt="{escape(item.name)}" loading="{loading}"{until}>\n'


def _thumb(item: PublicItem) -> str:
    return f"img/{item.id}.webp"


def _full(item: PublicItem, media: MediaAsset) -> str:
    return f"img/{item.id}-grande.{EXTENSIONS[media.content_type]}"


def _index(title: str, intro: str, rows: list[tuple[PublicItem, MediaAsset | None]]) -> str:
    cards = "".join(
        f"<li>\n{_image(item, media, _thumb(item), large=False)}"
        f"<h2>{escape(item.name)}</h2>\n{_paragraph(item.description, 'text')}{_price(item)}"
        f'<a class="button" href="oferta/{item.id}.html">Ver detalhes'
        f'<span class="sr-only"> de {escape(item.name)}</span></a>\n'
        f'<p class="store-note">Link de afiliado, vendido n{ARTICLE[item.platform]}'
        f" {escape(item.platform_name)}</p>\n</li>\n"
        for item, media in rows
    )
    body = (
        f'<main class="store">\n<header>\n<h1>{escape(title)}</h1>\n'
        f"{_paragraph(intro, 'store-intro')}{DISCLOSURE}\n</header>\n"
        f'<ul class="store-grid">\n{cards}</ul>\n</main>'
    )
    return _document(title, intro, body, "")


def _offer(item: PublicItem, media: MediaAsset | None) -> str:
    picture = ""
    if media:
        picture = (
            f"<div>\n{_image(item, media, f'../{_full(item, media)}', large=True)}"
            f"{_paragraph(item.image_credit or '', 'store-note')}</div>\n"
        )
    store = f"{ARTICLE[item.platform]} {escape(item.platform_name)}"
    body = (
        '<main class="store store-item">\n'
        '<p><a href="../index.html">Voltar para todos os produtos</a></p>\n'
        f"<article>\n{picture}<div>\n<h1>{escape(item.name)}</h1>\n"
        f"{_paragraph(item.description, 'text')}{_price(item)}{DISCLOSURE}\n"
        f"<p>O botão abre {store} em outra aba, no endereço"
        f" <strong>{escape(item.destination)}</strong>."
        " A compra, o pagamento e a entrega são com a loja.</p>\n"
        f'<a class="button" href="{escape(item.url)}" target="_blank"'
        f' rel="sponsored nofollow noopener noreferrer">Ir para {store} (link de afiliado)</a>\n'
        "</div>\n</article>\n</main>"
    )
    return _document(item.name, item.description, body, "../")


def build_site(db: Session) -> Package:
    page = service.public_landing(db, preview=True)
    rows = service.public_rows(db)
    if not rows:
        raise ConflictError("Adicione ao menos um produto visível, com link, antes de baixar.")
    # Arquivo sem nome: o sistema operacional o apaga ao fechar, mesmo em uma queda.
    output = tempfile.TemporaryFile()  # noqa: SIM115
    try:
        with ZipFile(output, "w", ZIP_DEFLATED) as site:
            for source in sorted(STATIC.iterdir()):
                site.writestr(source.name, source.read_bytes())
            site.writestr("index.html", _index(page.title, page.intro, rows))
            site.writestr("404.html", _document("Página não disponível", "", NOT_FOUND, "/"))
            for item, media in rows:
                site.writestr(f"oferta/{item.id}.html", _offer(item, media))
                if media:
                    small = read_file(db, media.id, thumbnail=True)
                    site.writestr(_thumb(item), small, ZIP_STORED)
                    large = read_file(db, media.id, thumbnail=False)
                    site.writestr(_full(item, media), large, ZIP_STORED)
        size = output.tell()
        output.seek(0)
    except OSError as exc:
        output.close()
        raise ConflictError(
            "Não foi possível montar a página. Confira o espaço em disco e tente de novo."
        ) from exc
    except Exception:
        output.close()
        raise
    return Package(output, size, f"pagina-de-ofertas-{today():%Y-%m-%d}.zip")
