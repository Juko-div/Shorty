/* Un menu de choix dessiné pour Shorty : un bouton, et sa liste qui s'ouvre à côté. Au clavier : flèches, première lettre, Entrée, Échap. */
const COCHE = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3.5 8.5l3 3 6-7"/></svg>', CHEVRON = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M5 6.5L8 9.5l3-3"/></svg>';
let listeOuverte = null;
/* `options` : { valeur, nom, court, note, dessin, groupe }. `cle` retrouve le bouton quand la page a été refaite pendant que la liste était ouverte. */
function menuChoix(cle, titre, options, valeur, faire) {
  const b = el('button', 'choix', `<span></span>${CHEVRON}`); b.type = 'button'; b.dataset.choix = cle; b.setAttribute('aria-haspopup', 'listbox'); b.setAttribute('aria-expanded', 'false');
  const dire = v => { valeur = v; const o = options.find(o => o.valeur === v) || options[0]; b.firstChild.textContent = o.court || o.nom; b.setAttribute('aria-label', `${titre}, ${o.court || o.nom}`); }; dire(valeur);
  const ouvrir = () => ouvrirListe(b, titre, options, valeur, v => { dire(v); faire(v); });
  b.onclick = () => listeOuverte?.cle === cle ? fermerListe() : ouvrir(); b.onkeydown = e => { if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); ouvrir(); } }; return b;
}
function fermerListe(rendre = true) {
  if (!listeOuverte) return; const { l, b, cle } = listeOuverte; listeOuverte = null; l.remove(); b.setAttribute('aria-expanded', 'false');
  if (rendre) (b.isConnected ? b : $$('[data-choix]').find(x => x.dataset.choix === cle))?.focus({ preventScroll: true });
}
function ouvrirListe(b, titre, options, valeur, faire) {
  fermerListe(false); const l = el('div', 'liste'), corps = el('div', 'corps'); corps.setAttribute('role', 'listbox'); corps.setAttribute('aria-label', titre); let groupe;
  for (const o of options) {
    if (o.groupe && o.groupe !== groupe) corps.append(el('p', '', net(o.groupe))); groupe = o.groupe;
    const x = el('button', 'option', `<span>${net(o.nom)}</span>${o.note ? `<i>${net(o.note)}</i>` : ''}${COCHE}${o.dessin || ''}`); x.type = 'button'; x.setAttribute('role', 'option'); x.setAttribute('aria-selected', o.valeur === valeur);
    x.dataset.cherche = `${o.groupe || ''} ${o.nom}`.toLowerCase(); x.onclick = () => { fermerListe(); if (o.valeur !== valeur) faire(o.valeur); }; corps.append(x);
  }
  const visibles = () => $$('.option', corps).filter(x => !x.hidden);
  if (options.some(o => o.groupe) && options.length > 9) { // Une longue liste de comptes se cherche.
    const i = el('input'); i.placeholder = T('Search an account'); i.setAttribute('aria-label', i.placeholder); i.spellcheck = false; l.append(i);
    i.oninput = () => { const q = i.value.trim().toLowerCase(); $$('.option', corps).forEach(x => { x.hidden = !x.dataset.cherche.includes(q); }); $$('p', corps).forEach(p => { p.hidden = !!q; }); };
  }
  l.append(corps); document.body.append(l); listeOuverte = { l, b, cle: b.dataset.choix }; b.setAttribute('aria-expanded', 'true');
  const r = b.getBoundingClientRect(), bas = innerHeight - r.bottom - 18, haut = r.top - 58, dessus = bas < Math.min(l.offsetHeight, 220) && haut > bas;
  l.style.maxHeight = `${Math.min(420, dessus ? haut : bas)}px`; l.style.minWidth = `${r.width}px`; l.style.left = `${Math.max(12, Math.min(r.left, innerWidth - l.offsetWidth - 12))}px`; l.style[dessus ? 'bottom' : 'top'] = `${dessus ? innerHeight - r.top + 6 : r.bottom + 6}px`;
  (l.querySelector('input') || corps.querySelector('[aria-selected=true]') || corps.querySelector('.option')).focus({ preventScroll: true }); corps.querySelector('[aria-selected=true]')?.scrollIntoView({ block: 'nearest' });
  l.onkeydown = e => {
    const v = visibles(), n = v.indexOf(document.activeElement), vers = { ArrowDown: n + 1, ArrowUp: n < 0 ? v.length - 1 : n - 1, Home: 0, End: v.length - 1 }[e.key], ecrit = e.target.matches('input');
    if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); fermerListe(); } else if (e.key === 'Tab') fermerListe();
    else if (vers != null && !(ecrit && ['Home', 'End'].includes(e.key))) { e.preventDefault(); v[(vers + v.length) % v.length]?.focus(); }
    else if (ecrit && e.key === 'Enter') { e.preventDefault(); v[0]?.click(); }
    else if (!ecrit && e.key.length === 1 && e.key !== ' ' && !e.ctrlKey) { const s = [...v.slice(n + 1), ...v].find(x => x.textContent.trim().toLowerCase().startsWith(e.key.toLowerCase())); s?.focus(); }
  };
}
addEventListener('pointerdown', e => { if (listeOuverte && !listeOuverte.l.contains(e.target) && !e.target.closest?.('[data-choix]')) fermerListe(false); }, true);
addEventListener('scroll', e => { if (listeOuverte && !listeOuverte.l.contains(e.target)) fermerListe(false); }, true);
addEventListener('resize', () => fermerListe(false));
