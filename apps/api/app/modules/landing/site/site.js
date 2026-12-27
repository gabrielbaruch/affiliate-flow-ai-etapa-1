// O arquivo publicado não muda sozinho: preço antigo e imagem com licença vencida saem por aqui.
const now = Date.now();
for (const element of document.querySelectorAll("[data-until]")) {
  if (now >= Date.parse(element.dataset.until)) element.remove();
}
for (const element of document.querySelectorAll("[data-after]")) {
  if (now >= Date.parse(element.dataset.after)) element.hidden = false;
}
