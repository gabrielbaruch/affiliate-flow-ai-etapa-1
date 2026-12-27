FROM ubuntu:24.04
RUN apt-get update \
    && apt-get install -y --no-install-recommends openssh-client \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --uid 1001 --create-home tunel \
    && install -d -o tunel -g tunel -m 700 /chave
COPY entrada.sh /entrada.sh
USER tunel
ENTRYPOINT ["sh", "/entrada.sh"]
