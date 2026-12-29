/* La conversation : ce que la personne demande, les étapes, la réponse et les clips qu'elle cite. */
const RANGE = 'fils ' + SHORTY.maison, filHote = $('#fil');
let FILS = []; try { FILS = JSON.parse(localStorage[RANGE]) || []; } catch {}
FILS.forEach(f => f.messages.forEach(m => m.blocs?.forEach(b => { if (b.etat === 'ici') b.etat = 'non'; })));
const garderFils = () => { FILS.sort((a, b) => b.date - a.date); for (let n = FILS.length; n >= 0; n = n ? n >> 1 : -1) { try { localStorage[RANGE] = JSON.stringify(FILS.slice(0, Math.min(n, 80)), (c, v) => c[0] === '_' ? undefined : v); return; } catch {} } }; // Plus de place : les plus vieux partent.
const filDe = id => FILS.find(f => f.id === id), actif = () => { const f = filDe(etat.fil), c = campagneIci(); return !c || f?.campagne === c.name ? f : etat.neuve === c.name ? undefined : FILS.find(x => x.campagne === c.name); }; // Elle reste ouverte pendant qu'on cherche une vidéo ailleurs. Une campagne retrouve la sienne, sauf si on vient de la quitter avec la croix.

function menuFils() {
  const section = $('#menu [data-nom="montages"]'); section.hidden = !FILS.length;
  $('#fils').replaceChildren(...FILS.map(f => {
    const l = el('div', 'ligne'), b = el('button', IA.occupe(f.id) ? 'vif' : '', `<span>${net(f.nom)}</span>`), o = el('button', 'oter', CORBEILLE);
    b.dataset.fil = f.id; b.title = f.nom; b.onclick = () => ouvrirFil(f.id); o.title = T('Delete'); o.setAttribute('aria-label', T('Delete the chat {name}', { name: f.nom })); o.onclick = () => supprimer(f, l); l.append(b, o); return l;
  })); curseur.b = null; tenir();
}
const CORBEILLE = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3 4.5h10M6.3 4.5V2.8h3.4v1.7M4.4 4.5l.6 8.7h6l.6-8.7"/></svg>';
/* Elle quitte le menu tout de suite. L'IA qui y travaille n'est arrêtée qu'une fois le retour impossible : annuler ne perd rien. */
function supprimer(f, ligne) {
  const ouverte = etat.fil === f.id, devant = ouverte && etat.vue === 'fil'; FILS = FILS.filter(x => x !== f); garderFils();
  if (ouverte) etat.fil = null; if (devant) { aller('accueil'); filHote.replaceChildren(); } else { choixIa(); bouton(); placer(); }
  if (calme) menuFils(); else gsap.to(ligne, { height: 0, opacity: 0, duration: .2, ease: 'power2.inOut', onComplete: menuFils });
  annonce(T('Chat deleted, the clips stay'), () => { FILS.push(f); garderFils(); menuFils(); if (devant && etat.vue === 'accueil' && !etat.fil) ouvrirFil(f.id); }, () => { f._file = null; IA.fermer(f.id, true); });
}
const ailleurs = f => filDe(f.id) && (etat.fil !== f.id || etat.vue !== 'fil'); // Une conversation supprimée ne prévient plus.

/* ---------- Le choix de l'IA, gardé d'une fois sur l'autre et fixé dans une conversation commencée ---------- */
function choixIa() { const f = actif(), nom = f ? f.ia : garde.ia || 'claude'; $('#ia').toggleAttribute('data-fixe', !!f); $$('#ia button').forEach(b => b.setAttribute('aria-pressed', b.dataset.ia === nom)); }
$$('#ia button').forEach(b => b.onclick = () => { if (actif()) return; const autre = b.getAttribute('aria-pressed') === 'true' && boite.classList.contains('dock') ? { claude: 'chatgpt', chatgpt: 'claude' }[b.dataset.ia] : b.dataset.ia; garder({ ia: autre }); choixIa(); saisie.focus(); });
function bouton() { const f = etat.vue === 'fil' && !etat.clip && actif(), arret = !!f && IA.occupe(f.id) && !saisie.value.trim() && !jetons.length; $('#envoi').classList.toggle('arret', arret); $('#envoi').setAttribute('aria-label', T(arret ? 'Stop' : 'Send')); }

/* ---------- Mise en page de la réponse : paragraphes, listes, gras et code, rien d'autre ---------- */
const CLIP_CITE = /(?:[a-z]:[\\/][^\s"'`<>|]*?[\\/])?output[\\/][^\s"'`<>|*]+?\.mp4/gi;
const APERCU_CITE = /temp[\\/]clip_previews[\\/][\w\\/.-]+?\.(?:mp4|png|jpe?g)/gi; // Un aperçu de Shorty se regarde sur place, sans devenir une version.
const clipCite = f => { const c = f.replace(/\\/g, '/').replace(/^.*?(?=output\/)/i, ''); return CLIPS.find(x => x.versions.some(v => v.chemin === c)); };
const enLigne = t => net(t).replace(CLIP_CITE, f => { const c = clipCite(f); return c ? `<b>${net(c.titre)}</b>` : f; }).replace(/`<b>(.*?)<\/b>`/g, '<b>$1</b>').replace(/`([^`\n]+)`/g, '<code>$1</code>').replace(/\*\*([^*\n]+)\*\*/g, '<b>$1</b>').replace(/\[([^\]\n]+)\]\([^)\n]*\)/g, '$1');
function miseEnPage(t) {
  return t.split(/```\w*\n?/).map((bout, i) => i % 2 ? `<pre>${net(bout.trim())}</pre>` : bout.split(/\n{2,}/).filter(p => p.trim()).map(p => {
    const l = p.trim().split('\n'), puce = /^\s*[-*•]\s+/, num = /^\s*\d+[.)]\s+/;
    for (const [r, b] of [[puce, 'ul'], [num, 'ol']]) if (l.every(x => r.test(x))) return `<${b}>${l.map(x => `<li${b === 'ol' ? ` value="${parseInt(x)}"` : ''}>${enLigne(x.replace(r, ''))}</li>`).join('')}</${b}>`;
    return l.map(x => puce.test(x) ? `<ul><li>${enLigne(x.replace(puce, ''))}</li></ul>` : /^#+\s/.test(x) ? `<p><b>${enLigne(x.replace(/^#+\s*/, ''))}</b></p>` : `<p>${enLigne(x)}</p>`).join('');
  }).join('')).join('');
}

/* ---------- Affichage ---------- */
const duMessage = m => el('div', `moi${m.file ? ' file' : ''}`, `${net(m.texte)}${m.pieces?.length ? `<span class="pieces">${m.pieces.map(j => `<span class="jeton">${j.img ? `<img src="${net(j.img)}" alt="">` : `<span class="pic">${net(j.pic || '▸')}</span>`}<span>${net(j.nom)}</span></span>`).join('')}</span>` : m.joints ? `<span class="source">${net(m.joints)}</span>` : ''}`);
function duBloc(b, m) {
  if (b.t === 'texte') return el('div', 'texte', miseEnPage(b.v));
  if (b.t === 'souci') return el('p', 'souci', net(b.v));
  if (b.t === 'accord') {
    const e = el('div', 'accord', `<p><b>${T('{ai} needs your OK', { ai: NOMS_IA[m.ia] })}</b><br>${net(b.quoi)}</p>${b.detail ? `<code>${net(b.detail)}</code>` : ''}<div><button type="button">${T('Allow')}</button><button type="button">${T('Decline')}</button></div>`);
    $$('button', e).forEach((x, i) => x.onclick = () => b._rendre(!i)); return e;
  }
  const vit = b.l.find(x => x.etat === 'ici') || (m._vit && b === m.blocs.at(-1) && b.l.at(-1)), d = el('details', `etapes${vit ? ' vit' : ''}`, `<summary><span>${net((vit || (b.l.length === 1 ? b.l[0] : { nom: T('{n} steps', { n: b.l.length }) })).nom)}</span><i></i></summary><ul>${b.l.map(x => `<li class="${x.etat}" title="${net(x.detail || '')}">${net(x.nom)}</li>`).join('')}</ul>`);
  d.open = !!b._ouvert; d.ontoggle = () => { b._ouvert = d.open; }; if (vit) { d.dataset.debut = vit.debut || 0; } return d;
}
function duLui(m) {
  const e = el('div', 'lui'); e.append(...m.blocs.map(b => duBloc(b, m)));
  if (m._vit && !m.blocs.some(b => b.t === 'accord') && m.blocs.at(-1)?.t !== 'etapes') { const a = el('div', 'etapes vit', `<summary><span>${m.blocs.length ? T('Still working') : T('{ai} is starting', { ai: NOMS_IA[m.ia] })}</span></summary>`); if (!m.blocs.length || m._calme) e.append(a); }
  const cites = [...new Set(m.blocs.filter(b => b.t === 'texte').flatMap(b => b.v.match(CLIP_CITE) || []).map(clipCite).filter(Boolean))];
  if (cites.length && !m._vit) { const r = el('div', 'resultats'); r.append(...cites.map(c => carte(c))); e.append(r); }
  const apercus = [...new Set(m.blocs.filter(b => b.t === 'texte').flatMap(b => b.v.match(APERCU_CITE) || []).map(f => f.replace(/\\/g, '/')))];
  if (apercus.length && !m._vit) { const r = el('div', 'resultats'); r.append(...apercus.map(f => /mp4$/i.test(f) ? Object.assign(el('video', 'apercu'), { src: adresse(f), controls: true, loop: true, preload: 'metadata' }) : Object.assign(el('img', 'apercu'), { src: adresse(f), alt: T('Preview') }))); e.append(r); }
  return e;
}
const enBas = () => { const v = $('#v-fil'); return v.scrollHeight - v.scrollTop - v.clientHeight < 90; };
const descendre = () => { $('#v-fil').scrollTop = 1e7; };
function peindre(f, m) { // Seule la réponse en cours se redessine, au plus une fois par image.
  if (etat.fil !== f.id || m._prevu) return; m._prevu = true;
  requestAnimationFrame(() => { m._prevu = false; if (etat.fil !== f.id) return; const suit = enBas(), e = duLui(m); m._place?.isConnected ? m._place.replaceWith(e) : filHote.append(e); m._place = e; if (suit) descendre(); });
}
function ouvrirFil(id) {
  const f = filDe(id); if (!f) return; etat.fil = id;
  filHote.replaceChildren(...f.messages.map(m => { const e = m.de === 'moi' ? duMessage(m) : duLui(m); m._place = e; return e; })); aller('fil'); descendre(); choixIa(); bouton();
}
/* Un clip cité pendant son rendu n'existe pas encore : on repasse quand la galerie le connaît. */
function resultatsArrives() { const f = actif(); if (f) f.messages.filter(m => m.de !== 'moi' && !m._vit).slice(-3).forEach(m => peindre(f, m)); }
setInterval(() => { const d = $('#fil .vit[data-debut]'), s = d && +d.dataset.debut ? Math.round((Date.now() - d.dataset.debut) / 1000) : 0; if (s > 4) d.querySelector('i').textContent = temps(s); }, 1000);

/* ---------- Envoyer ---------- */
const nommer = t => { const n = t.split('\n')[0].replace(/https?:\S+/g, '').trim() || T('New edit'); return n.length > 42 ? n.slice(0, 42).replace(/\s+\S*$/, '') + '…' : n; };
function demander(f, q) {
  const m = { de: 'lui', ia: f.ia, blocs: [], _vit: true }, dernier = () => m.blocs.at(-1), maj = () => peindre(f, m), textes = new Map(), gestes = new Map(); let calmeur;
  const vit = () => { m._calme = false; clearTimeout(calmeur); calmeur = setTimeout(() => { if (m._vit) { m._calme = true; maj(); } }, 1200); maj(); };
  const texte = c => { let b = textes.get(c); if (!b) { b = { t: 'texte', v: '' }; textes.set(c, b); m.blocs.push(b); } return b; }, sansAccord = id => { m.blocs = m.blocs.filter(b => b.id !== id || b.t !== 'accord'); };
  f.messages.push(m); f.date = Date.now(); garderFils(); peindre(f, m);
  const suite = IA.envoyer({ cle: f.id, ia: f.ia, session: f.session, texte: q, dit: {
    session(id) { f.session = id; garderFils(); },
    texte(c, ajout) { texte(c).v += ajout; vit(); },
    entier(c, v) { if (v.trim()) texte(c).v = v; vit(); },
    etape(id, nom, detail) { let b = dernier(); if (b?.t !== 'etapes') m.blocs.push(b = { t: 'etapes', l: [] }); const x = { nom, detail: String(detail || '').slice(0, 400), etat: 'ici', debut: Date.now() }; gestes.set(id, x); b.l.push(x); vit(); },
    fini(id, bien) { const x = gestes.get(id); if (x) x.etat = bien ? 'ok' : 'non'; vit(); },
    accord(id, quoi, detail, rendre) { m.blocs.push({ t: 'accord', id, quoi, detail, _rendre: oui => { rendre(oui).catch(() => {}); sansAccord(id); vit(); } }); if (ailleurs(f)) annonce(T('{ai} needs your OK', { ai: NOMS_IA[f.ia] })); maj(); },
    range(id) { sansAccord(id); maj(); },
    fin(souci, stoppe) {
      clearTimeout(calmeur); m._vit = false; m.blocs = m.blocs.filter(b => b.t !== 'accord' && (b.t !== 'texte' || b.v.trim())); gestes.forEach(x => { if (x.etat === 'ici') x.etat = stoppe ? 'non' : 'ok'; });
      if (stoppe) m.blocs.push({ t: 'texte', v: T('Stopped.') }); else if (souci) m.blocs.push({ t: 'souci', v: souci });
      f.date = Date.now(); garderFils(); maj(); menuFils(); bouton(); if (ailleurs(f)) annonce(T('{name}: answer ready', { name: f.nom }));
      const p = f._file; f._file = null; if (p) { p.m.file = false; p.m._place?.classList.remove('file'); f.messages.push(f.messages.splice(f.messages.indexOf(p.m), 1)[0]); filHote.append(p.m._place || ''); demander(f, p.q); }
    }
  } }); menuFils(); bouton(); return suite;
}
boite.addEventListener('submit', e => {
  e.preventDefault(); const t = saisie.value.trim(), ouvert = actif(), lu = vises(), joints = [...lu, ...jetons.filter(j => !j.video)], ici = campagneIci();
  if (!t && !jetons.length) { if (ouvert && IA.occupe(ouvert.id) && etat.vue === 'fil' && !etat.clip) IA.arreter(ouvert.id); else saisie.focus(); return; }
  if (!t && lu.some(j => !j.source)) { saisie.focus(); return annonce(T('Say what you want to change')); }
  if (ouvert?._file) return annonce(T('A message is already waiting'));
  const demande = t || (joints.some(j => j.source || j.chemin) ? T('Turn this into clips.') : T('Keep these choices for the edit.')), q = rediger(demande, joints, ici), pieces = joints.map(({ nom, img, pic }) => ({ nom, img, pic })), image = ici?.clips.find(x => x.picture)?.picture;
  if (ici) pieces.unshift({ nom: ici.name, img: image && adresse(image) });
  jetons.length = 0; $('#jetons').replaceChildren(); saisie.value = ''; saisie.style.height = 'auto';
  let f = ouvert; if (!f) { etat.neuve = null; f = { id: crypto.randomUUID(), nom: nommer(t || pieces.map(j => j.nom).join(', ')), ia: garde.ia || 'claude', session: null, campagne: ici?.name, date: Date.now(), messages: [] }; FILS.unshift(f); }
  if (etat.vue !== 'fil' || etat.clip || !ouvert) ouvrirFil(f.id);
  const m = { de: 'moi', texte: demande, pieces }; f.messages.push(m); filHote.append(m._place = duMessage(m));
  if (ouvert && IA.occupe(f.id)) { m.file = true; f._file = { m, q }; m._place.classList.add('file'); descendre(); return bouton(); }
  demander(f, q); descendre(); saisie.focus({ preventScroll: true });
});
choixIa();
