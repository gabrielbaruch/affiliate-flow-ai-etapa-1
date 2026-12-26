import pytest

from app.modules.platforms.rules import (
    InvalidUrlError,
    Platform,
    product_external_id,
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
