import pytest

from app.modules.platforms.rules import (
    InvalidUrlError,
    Platform,
    clean_url,
    product_external_id,
    recognize_url,
    validate_affiliate_url,
)

SHOPEE, ML = Platform.SHOPEE, Platform.MERCADO_LIVRE


@pytest.mark.parametrize(
    ("platform", "url", "expected"),
    [
        (SHOPEE, "https://shopee.com.br/Fone-Bluetooth-i.123.456", "123.456"),
        (SHOPEE, "https://shopee.com.br/product/123/456?sp_atk=x", "123.456"),
        (ML, "https://produto.mercadolivre.com.br/MLB-1828680414-controle-_JM", "MLB1828680414"),
        (ML, "https://www.mercadolivre.com.br/controle/p/MLB15570789?x=1#y", "p/MLB15570789"),
        (ML, "https://www.mercadolivre.com.br/controle/up/MLBU123456", "MLBU123456"),
    ],
)
def test_product_urls_accepted(platform, url, expected):
    assert product_external_id(platform, url) == expected


@pytest.mark.parametrize(
    ("platform", "url"),
    [
        (SHOPEE, "http://shopee.com.br/x-i.1.2"),
        (SHOPEE, "https://shopee.com.br/"),
        (SHOPEE, "https://shopee.com.br.evil.example/x-i.1.2"),
        (SHOPEE, "https://evil.example/shopee.com.br/x-i.1.2"),
        (SHOPEE, "https://shopee.com.br@evil.example/x-i.1.2"),
        (SHOPEE, "https://shopee.com.br:8443/x-i.1.2"),
        (SHOPEE, "https://shopee.com.br/x y-i.1.2"),
        (SHOPEE, 'https://shopee.com.br/"><script>-i.1.2'),
        (SHOPEE, "javascript:alert(1)"),
        (SHOPEE, "https://produto.mercadolivre.com.br/MLB-1-x"),
        (SHOPEE, "https://[::1/x-i.1.2"),
        (SHOPEE, "https://shopee.com.br/" + "a" * 2048 + "-i.1.2"),
        (ML, "https://shopee.com.br/x-i.1.2"),
        (ML, "https://lista.mercadolivre.com.br/fone"),
        (ML, "https://produto.mercadolivre.com.br/"),
        (ML, ""),
    ],
)
def test_product_urls_rejected(platform, url):
    with pytest.raises(InvalidUrlError):
        product_external_id(platform, url)


@pytest.mark.parametrize(
    ("platform", "url"),
    [
        (SHOPEE, "https://s.shopee.com.br/4AbCdEfGh"),
        (SHOPEE, "https://shope.ee/4AbCdEfGh"),
        (ML, "https://mercadolivre.com/sec/1AbCdEf"),
        (ML, "https://www.mercadolivre.com.br/sec/1AbCdEf"),
        (ML, "https://meli.la/1AbCdEf"),
        (ML, "https://www.mercadolivre.com.br/social/loja?matt_word=loja&matt_tool=123"),
    ],
)
def test_affiliate_urls_accepted(platform, url):
    validate_affiliate_url(platform, url)


@pytest.mark.parametrize(
    ("platform", "url"),
    [
        (SHOPEE, "https://shopee.com.br/Fone-i.123.456"),
        (SHOPEE, "https://meli.la/1AbCdEf"),
        (SHOPEE, "https://bit.ly/abcdef"),
        (SHOPEE, "https://s.shopee.com.br/"),
        (ML, "https://produto.mercadolivre.com.br/MLB-123-x"),
        (ML, "https://www.mercadolivre.com.br/social/loja"),
        (ML, "https://s.shopee.com.br/4AbCdEfGh"),
        (ML, "http://meli.la/1AbCdEf"),
    ],
)
def test_affiliate_urls_rejected(platform, url):
    with pytest.raises(InvalidUrlError):
        validate_affiliate_url(platform, url)


@pytest.mark.parametrize(
    ("platform", "copied", "expected"),
    [
        (SHOPEE, "shopee.com.br/Fone-i.123.456", "123.456"),
        (SHOPEE, "http://shopee.com.br/Fone-i.123.456", "123.456"),
        (SHOPEE, "https://shopee.com.br/Fone-Sem-Fio-Dobrável-i.123.456?sp=1", "123.456"),
        (SHOPEE, "https://m.shopee.com.br/Fone-i.123.456", "123.456"),
        (SHOPEE, "Olha que legal: https://shopee.com.br/Fone-i.123.456. Gostou?", "123.456"),
        (SHOPEE, "https://shopee.com.br/universal-link/Fone-i.123.456", "123.456"),
        (SHOPEE, "https://shopee.com.br/universal-link/product/123/456", "123.456"),
        (SHOPEE, "https://shopee.com.br/opaanlp/123/456?utm=a", "123.456"),
        (ML, "https://www.mercadolivre.com.br/fone/p/MLB1557/s?x=1", "p/MLB1557"),
        (ML, "https://produto.m.mercadolivre.com.br/MLB-1828680414-fone", "MLB1828680414"),
        (ML, "Veja: produto.mercadolivre.com.br/MLB-1828680414-fone", "MLB1828680414"),
    ],
)
def test_copied_addresses_are_cleaned(platform, copied, expected):
    url = clean_url(copied)
    assert product_external_id(platform, url) == expected
    assert url.isascii()
    assert clean_url(url) == url


@pytest.mark.parametrize(
    "copied",
    [
        "https://evil.example/shopee.com.br/x-i.1.2",
        "https://shopee.com.br@evil.example/x-i.1.2",
        "https://evil.example/?u=https://shopee.com.br/x-i.1.2",
        "evil-shopee.com.br/x-i.1.2",
        "usuario@shopee.com.br/x-i.1.2",
        "javascript:alert(1)",
        "http://evil.example/x-i.1.2",
        "",
    ],
)
def test_cleaning_does_not_let_other_sites_in(copied):
    with pytest.raises(InvalidUrlError):
        product_external_id(SHOPEE, clean_url(copied))


@pytest.mark.parametrize("url", ["https://br.shp.ee/abc123", "https://shp.ee/abc123"])
def test_app_short_links_explain_what_to_do(url):
    with pytest.raises(InvalidUrlError, match="copie o endereço completo"):
        product_external_id(SHOPEE, url)
    with pytest.raises(InvalidUrlError, match="copie o endereço completo"):
        recognize_url(url)


def test_affiliate_link_in_the_product_field_is_explained():
    with pytest.raises(InvalidUrlError, match="link de afiliado"):
        product_external_id(ML, "https://meli.la/1AbCdEf")
