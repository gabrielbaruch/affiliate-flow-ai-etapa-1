proxy_http_version 1.1;
proxy_set_header Connection "";
proxy_set_header Host $host;
# Substitui, em vez de somar: o valor enviado pelo visitante é descartado.
proxy_set_header X-Forwarded-For $remote_addr;
proxy_set_header X-Forwarded-Proto https;
proxy_set_header X-Forwarded-Host $host;
proxy_set_header Forwarded "";
proxy_connect_timeout 5s;
# Respostas grandes não vão para disco temporário.
proxy_max_temp_file_size 0;
