const dados = id => { const e = document.getElementById(id); return e && JSON.parse(e.textContent); };
const plano = t => t.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
function criarMapa(id) {
  const m = L.map(id).setView([-22, -49], 7);
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 18, attribution: '&copy; colaboradores do OpenStreetMap' }).addTo(m);
  return m;
}
const marcador = p => L.circleMarker([p.lat, p.lon], {
  radius: 7, weight: 2, color: '#fff', fillOpacity: 1, fillColor: p.ativa ? '#1f7a3a' : '#d0661b' });
function area(p, opacidade) {
  if (p.mancha) return L.imageOverlay(p.mancha.url, p.mancha.limites, { opacity: opacidade });
  if (p.raio) return L.circle([p.lat, p.lon], { radius: p.raio * 1000, weight: 1, color: '#1f7a3a', fillOpacity: opacidade });
  return null;
}
function balao(p) {
  const d = document.createElement('div'), t = document.createElement(p.url ? 'a' : 'b');
  t.textContent = p.nome; if (p.url) t.href = p.url;
  d.append(t, document.createElement('br'), p.info);
  return d;
}
const ponto = dados('ponto');
if (ponto) {
  const m = criarMapa('mapa'), a = area(ponto, .25);
  if (a) { a.addTo(m); m.fitBounds(ponto.mancha ? ponto.mancha.limites : a.getBounds()); }
  else m.setView([ponto.lat, ponto.lon], 11);
  marcador(ponto).addTo(m).bindPopup(balao(ponto));
}
const pontos = dados('pontos');
if (pontos) {
  const m = criarMapa('mapa-rede'), $ = id => document.getElementById(id);
  const opacidade = () => $('opacidade').value / 100;
  for (const p of pontos) {
    p.marca = marcador(p).bindPopup(balao(p)).addTo(m);
    const li = p.li = document.createElement('li'), b = document.createElement('button'), s = document.createElement('small');
    b.type = 'button'; b.className = 'link'; b.textContent = p.nome;
    b.onclick = () => { m.setView([p.lat, p.lon], 10); p.marca.openPopup(); };
    s.textContent = p.info; li.append(b, s);
    if (p.mancha || p.raio) {
      const l = document.createElement('label'), c = p.caixa = document.createElement('input');
      c.type = 'checkbox'; l.append(c, 'Exibir cobertura'); li.append(l);
      c.onchange = () => {
        if (c.checked) { p.area = area(p, opacidade()).addTo(m); p.marca.bringToFront(); }
        else if (p.area) { p.area.remove(); p.area = null; }
      };
    }
    $('itens').append(li);
  }
  if (pontos.length) m.fitBounds(pontos.map(p => [p.lat, p.lon]), { padding: [25, 25] });
  const filtrar = () => {
    let n = 0;
    for (const p of pontos) {
      const ok = plano(p.nome + ' ' + p.info).includes(plano($('busca').value)) &&
        ($('estado').value === '' || p.ativa === ($('estado').value === '1'));
      p.li.hidden = !ok; n += ok;
      if (ok) p.marca.addTo(m); else p.marca.remove();
    }
    $('conta').textContent = `${n} de ${pontos.length} estações.`;
  };
  $('busca').oninput = $('estado').onchange = filtrar; filtrar();
  $('opacidade').oninput = () => pontos.forEach(p => p.area &&
    (p.area.setOpacity ? p.area.setOpacity(opacidade()) : p.area.setStyle({ fillOpacity: opacidade() })));
  $('limpar').onclick = () => pontos.forEach(p => { if (p.caixa?.checked) { p.caixa.checked = false; p.caixa.onchange(); } });
}
