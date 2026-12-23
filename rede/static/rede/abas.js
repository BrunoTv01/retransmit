// Abas da ficha. Sem JavaScript, todas as seções aparecem em sequência.
const secoes = [...document.querySelectorAll('[data-aba]')];
if (secoes.length > 1) {
  const barra = document.createElement('div');
  barra.className = 'abas'; barra.setAttribute('role', 'tablist');
  const abrir = (i, foco) => secoes.forEach((s, j) => {
    s.hidden = i !== j;
    const b = barra.children[j];
    b.setAttribute('aria-selected', i === j); b.tabIndex = i === j ? 0 : -1;
    if (i === j) { if (foco) b.focus(); window.dispatchEvent(new Event('resize')); }
  });
  secoes.forEach((s, i) => {
    const b = document.createElement('button');
    s.id = 'aba-' + i; s.setAttribute('role', 'tabpanel');
    b.type = 'button'; b.setAttribute('role', 'tab'); b.setAttribute('aria-controls', s.id);
    b.textContent = s.dataset.aba + (s.dataset.n ? ` (${s.dataset.n})` : '');
    b.onclick = () => abrir(i);
    b.onkeydown = e => {
      const d = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
      if (d) abrir((i + d + secoes.length) % secoes.length, true);
    };
    barra.append(b);
  });
  secoes[0].parentNode.before(barra);
  abrir(0);
}
// Filtro das listas longas do formulário.
const plano = t => t.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
document.querySelectorAll('[data-filtra]').forEach(campo => {
  const lista = document.getElementById(campo.dataset.filtra), todas = [...lista.options];
  campo.hidden = false;
  lista.before(campo);
  campo.addEventListener('input', () => {
    const atual = lista.value, termo = plano(campo.value);
    lista.replaceChildren(...todas.filter(o => !o.value || o.value === atual || plano(o.text).includes(termo)));
    lista.value = atual;
  });
});
