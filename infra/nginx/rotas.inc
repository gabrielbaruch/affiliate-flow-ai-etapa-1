# Limites e destinos, iguais na VPS e na ponte.
client_max_body_size 1m;
limit_conn conexoes 40;

location = /api/v1/auth/login {
    limit_req zone=login burst=10 nodelay;
    include /etc/nginx/proxy.inc;
    proxy_pass http://api;
}

# Envios: a API confere a sessão antes de aceitar o corpo, por isso ele não espera em disco aqui.
location ~ "^/api/v1/(media|media/[0-9a-f-]+/license-proofs|(analytics/)?imports(/preview)?)$" {
    limit_req zone=api burst=40 nodelay;
    client_max_body_size 51m;
    include /etc/nginx/proxy.inc;
    proxy_request_buffering off;
    proxy_read_timeout 180s;
    proxy_pass http://api;
}

# Vídeo pronto: chega em partes de até 8 MB, e uma queda repete só a parte.
location ~ "^/api/v1/uploads/[0-9a-f-]+/parts$" {
    limit_req zone=api burst=100 nodelay;
    client_max_body_size 8m;
    include /etc/nginx/proxy.inc;
    proxy_request_buffering off;
    proxy_read_timeout 180s;
    proxy_pass http://api;
}

location /api/ {
    limit_req zone=api burst=100 nodelay;
    include /etc/nginx/proxy.inc;
    proxy_pass http://api;
}

# Arquivos do site, com nome único por versão.
location /_next/static/ {
    include /etc/nginx/proxy.inc;
    proxy_pass http://web;
}

location / {
    limit_req zone=site burst=60 nodelay;
    include /etc/nginx/proxy.inc;
    proxy_pass http://web;
}
