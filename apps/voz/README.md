# Serviço de voz

Transforma texto em fala, no próprio computador e sem internet. Usa o [Piper](https://github.com/OHF-Voice/piper1-gpl), que é GPL-3.0-or-later; por isso **o código desta pasta também é GPL-3.0-or-later** e roda separado do resto do sistema, que só conversa com ele por HTTP.

| Voz | Dados de treino | Licença dos dados |
|---|---|---|
| cadu | [voice-datasets](https://github.com/OHF-Voice/voice-datasets) | CC0 |
| jeff | [voice-datasets](https://github.com/OHF-Voice/voice-datasets) | CC0 |

Os modelos são baixados na construção da imagem, de uma revisão fixa, e conferidos por SHA-256.

`POST /falar` recebe `{"text", "voice", "speed"}` e devolve o WAV em base64 com o tempo de cada palavra. `GET /saude` lista as vozes.
