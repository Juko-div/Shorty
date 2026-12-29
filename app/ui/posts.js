/* La page d'une campagne : une bande par compte, ce qui va partir puis ce qui est en ligne. Un bouton déplace un post dans Schedchie, le moteur le confirme avant que la page change. */
const BIENTOT = 180000, SANS_RETOUR = 60000; // Un post publié part 3 minutes plus tard, et s'annule tant qu'il reste une minute.
const agites = new Set(), avant = new Map(), grands = new Set(); // Ce qui bouge en ce moment, où était un post avant « Publier », et les listes dépliées.
let volets = {}, heureOuverte = null; // Le panneau ouvert dans une bande, et le clip dont on choisit l'heure. Leurs formulaires passent d'un affichage à l'autre : rien de ce qui s'écrit ne se perd.
const heure = d => d.toLocaleTimeString(LANGUE === 'fr' ? 'fr-FR' : 'en-GB', { hour: '2-digit', minute: '2-digit' });
const dateDe = (d, avecHeure = true) => d.toLocaleString(LANGUE === 'fr' ? 'fr-FR' : 'en-GB', { day: 'numeric', month: 'short', ...(d.getFullYear() !== new Date().getFullYear() && { year: 'numeric' }), ...(avecHeure && { hour: '2-digit', minute: '2-digit' }) });
function depart(at) {
  const d = new Date(at), jours = Math.round((new Date(d).setHours(0, 0, 0, 0) - new Date().setHours(0, 0, 0, 0)) / 864e5);
  return jours === 0 ? heure(d) : jours === 1 ? T('Tomorrow, {hour}', { hour: heure(d) }) : dateDe(d);
}
function age(at) {
  const m = Math.floor((Date.now() - new Date(at)) / 60000);
  return m < 1 ? T('Just now') : m < 60 ? T('{n} min ago', { n: m }) : m < 1440 ? T('{n} h ago', { n: Math.floor(m / 60) }) : dateDe(new Date(at), false);
}
const part = p => p.state === 'scheduled' && !p.held && new Date(p.at) - Date.now() <= BIENTOT;
const rythme = m => !m ? T('By hand') : m === 60 ? T('Every hour') : m % 60 ? T('Every {n} minutes', { n: m }) : T('Every {n} hours', { n: m / 60 });
/* Un numéro de fichier, « 18 Bails Out », ne dit rien du clip. */
const nomClip = x => /(^|\/)\d\d[ _][^/]*$/.test(x.file) ? x.title.replace(/^\d\d (?=\S)/, '') : x.title;

/* ---------- Déplacer ---------- */
const REFUS_POST = { left: T('This post is already leaving or online'), gone: T('This post is no longer in Schedchie'), too_soon: T('Choose an hour at least 3 minutes away'), busy: T('Another change is under way, try again') };
async function deplacer(c, moves, rhythm, dit) {
  if (moves.some(m => agites.has(m.key))) return false; // Un double clic.
  moves.forEach(m => agites.add(m.key)); poserCampagnes(); let r;
  try { const number = await moteur({ demande: 'steer', campaign: c.id, moves, rhythm }); while (!(r = await moteur({ demande: 'steered', number })).over) await new Promise(ok => setTimeout(ok, 300)); } catch (e) { r = { refused: [{ message: enClair(e) }] }; }
  await lireCampagnes(); moves.forEach(m => agites.delete(m.key)); poserCampagnes();
  const [x] = r.refused; if (!x) { if (dit) annonce(dit); return true; }
  annonce(REFUS_POST[x.why] || T(x.stop ? 'Schedchie did not confirm the change. {text}' : 'Not changed. {text}', { text: x.message || '' })); return false;
}
async function publier(c, p) { const lieu = p.held || p.state !== 'scheduled' ? 'reserve' : p.at; if (await deplacer(c, [{ key: p.key, when: 'now' }])) avant.set(p.key, lieu); }
function annuler(c, p) { const lieu = avant.get(p.key) || 'reserve', tard = lieu !== 'reserve' && new Date(lieu) - Date.now() < BIENTOT + 15000; avant.delete(p.key); deplacer(c, [{ key: p.key, when: tard ? 'reserve' : lieu }], null, T(tard || lieu === 'reserve' ? 'Canceled, the post is in reserve' : 'Canceled, the post keeps its former hour')); }

/* ---------- Une carte ---------- */
const geste = (nom, f, cls = '') => { const b = el('button', cls, net(nom)); b.dataset.geste = nom; b.onclick = f; return b; };
function choisirHeure(c, p) {
  const deux = n => String(n).padStart(2, '0'), d = new Date(p.held || new Date(p.at) < Date.now() ? Date.now() + 36e5 : p.at), jour = x => `${x.getFullYear()}-${deux(x.getMonth() + 1)}-${deux(x.getDate())}`;
  const f = el('form', 'heure', `<input type="date" required min="${jour(new Date())}" value="${jour(d)}" aria-label="${net(T('Day'))}"><input type="time" required value="${deux(d.getHours())}:${deux(d.getMinutes())}" aria-label="${net(T('Hour'))}"><span><button class="plein">${T('OK')}</button><button type="button">${T('Close')}</button></span>`);
  const fin = () => { heureOuverte = null; poserCampagnes(); };
  f.onsubmit = e => { e.preventDefault(); const at = new Date(`${f[0].value}T${f[1].value}`); if (at - Date.now() < BIENTOT) return annonce(REFUS_POST.too_soon); heureOuverte = null; deplacer(c, [{ key: p.key, when: at.toISOString() }], null, T('Leaves: {hour}', { hour: depart(at) })); };
  f.onkeydown = e => { if (e.key === 'Escape') { e.stopPropagation(); fin(); } }; f.querySelector('[type=button]').onclick = fin;
  heureOuverte = { cle: p.key, f }; poserCampagnes(); f[1].focus();
}
function cartePost(c, x, p, bande) {
  const connu = !x.gone && clip(x.id), k = el('article', 'k'), b = el('button', 'carte', `<span class="media">${x.picture ? `<img src="${adresse(x.picture)}" alt="" loading="lazy" decoding="async" draggable="false">` : ''}</span>`), plus = el('div', 'plus'), pied = el('div', 'pied-k');
  b.setAttribute('aria-label', T('Play {name}', { name: nomClip(x) })); b.disabled = !connu; b.dataset.id = x.id; b.dataset.geste = 'lire'; b.onclick = () => ouvrir(clip(x.id), b.firstChild, [...new Set($$('#registre .carte:not(:disabled)').map(y => y.dataset.id))]);
  k.dataset.cle = p ? p.key : x.id; const marque = t => b.firstChild.append(el('span', 'marque-k', net(t))), dire = (t, cls = '') => pied.append(el('p', cls, net(t)));
  const lien = () => plus.append(geste(T(p ? 'Another link' : 'Paste a link'), () => { volets = { [bande]: { lien: x } }; poserCampagnes(); $('#registre .coller input')?.focus(); }));
  const heureDe = () => plus.append(geste(T(p.held ? 'Give an hour' : 'Change the hour'), () => choisirHeure(c, p))), reserve = () => plus.append(geste(T('In reserve'), () => deplacer(c, [{ key: p.key, when: 'reserve' }], null, T('In reserve, it leaves when you say so'))));
  if (!p) { if (x.gone) dire(T('The video file is gone')); else if (c.id) lien(); }
  else if (agites.has(p.key)) dire(T('One moment…'), 'agite');
  else if (part(p)) {
    const reste = new Date(p.at) - Date.now(); marque(T('Going out'));
    if (reste > 0) { const t = el('p', 'compte'); t.dataset.at = p.at; pied.append(t); } else dire(T('The link follows'));
    if (reste > SANS_RETOUR) pied.append(geste(T('Undo'), () => annuler(c, p), 'go doux'));
  } else if (p.state === 'scheduled') {
    if (!p.held) marque(depart(p.at)); heureDe(); if (!p.held) reserve(); pied.append(geste(T(p.held ? 'Publish' : 'Publish now'), () => publier(c, p), p.held ? 'go' : 'go doux'));
  } else if (p.state === 'failed') { marque(T('Failed')); dire(p.error || '', 'raison-k'); pied.lastChild.title = p.error || ''; if (!p.by_hand) { heureDe(); reserve(); pied.append(geste(T('Publish again'), () => publier(c, p), 'go doux')); } }
  else if (p.state !== 'published') dire(T(p.state === 'sending' ? 'Being checked' : 'Not found in Schedchie'));
  else {
    if (p.private) marque(T('Private trial')); dire(age(p.at)); pied.lastChild.title = dateDe(new Date(p.at));
    if (p.url) { plus.append(geste(T('Open'), () => invoke('ouvrir_lien', { url: p.url }).catch(e => annonce(enClair(e))))); const l = geste(T('Copy link'), () => copier(p.url, T('Link copied'))); plus.append(l); } else dire(T(p.no_link ? 'Copy its link from TikTok' : 'Link on its way'));
    if (p.by_hand) plus.append(geste(T('Remove this link'), () => retirer(c, p, true))); if (!x.gone && c.id) lien();
  }
  if (p && heureOuverte?.cle === p.key && ['scheduled', 'failed'].includes(p.state) && !agites.has(p.key) && !part(p)) pied.replaceChildren(heureOuverte.f);
  const im = el('div', 'im'); im.append(b); if (plus.children.length && !agites.has(p?.key)) im.append(plus); k.append(im, el('h3', '', net(nomClip(x))), pied); k.querySelector('h3').title = x.title; return k;
}

/* ---------- Une bande ---------- */
function lot(nom, cle, cartes, cls = '') {
  const l = el('div', `lot ${cls}`), t = el('h3', 'dit-lot', `${net(nom)}<i>${cartes.length}</i>`), f = el('div', 'file'), v = geste(T(grands.has(cle) ? 'Show less' : 'Show all'), () => { grands.delete(cle) || grands.add(cle); poserCampagnes(); }, 'tout-voir');
  l.classList.toggle('grand', grands.has(cle)); f.dataset.file = cle; f.append(...cartes); t.append(v); l.append(t, f); return l;
}
function proposer(c, b, moves, minutes) {
  const noms = new Map(b.posts.map(({ x, p }) => [p.key, x])), v = el('div', 'propose'), appliquer = geste(T('Apply'), () => { volets = {}; deplacer(c, moves, { [b.compte]: minutes }, T('Rhythm changed')); }, 'plein');
  v.append(el('p', '', net(minutes ? T('{rhythm}: here are the new hours. Nothing has moved yet.', { rhythm: rythme(minutes) }) : T('{n} posts go into reserve. Each one leaves when you say so.', { n: moves.length }))));
  if (minutes) v.append(el('ol', '', moves.map(m => { const x = noms.get(m.key); return `<li>${x?.picture ? `<img src="${adresse(x.picture)}" alt="">` : ''}<span>${net(x ? nomClip(x) : '')}</span><time>${net(depart(m.when))}</time></li>`; }).join('')));
  const g = el('div'); g.append(appliquer, geste(T('Keep as it was'), () => { volets = {}; poserCampagnes(); })); v.append(g); return v;
}
async function changerRythme(c, b, minutes) {
  let moves; try { moves = await moteur({ demande: 'rhythm', campaign: c.id, account: b.compte, minutes }); } catch (e) { annonce(enClair(e)); return poserCampagnes(); }
  if (moves.length) { volets = { [b.cle]: { moves, minutes } }; return poserCampagnes(); } volets = {}; deplacer(c, [], { [b.compte]: minutes }, T('Rhythm changed'));
}
function poserBande(c, b) {
  const s = el('section', 'bande-k'), h = el('header', '', `<h2>${RESEAUX[b.reseau]}<i>${net(b.nom)}</i></h2>`), r = el('div', 'lots'), v = volets[b.cle], cartes = l => l.map(({ x, p }) => cartePost(c, x, p, b.cle)); s.append(h, r);
  if (b.compte && c.id) {
    const ici = c.rhythms[b.compte], choix = [...new Set([0, 60, 120, 180, 240, 360, ici])].sort((x, y) => x - y), m = el('select', 'mode', choix.map(n => `<option value="${n}"${n === (v?.moves ? v.minutes : ici) ? ' selected' : ''}>${net(rythme(n))}</option>`).join(''));
    m.setAttribute('aria-label', T('Rhythm of {name}', { name: b.nom || RESEAUX[b.reseau] })); m.dataset.geste = 'rythme'; m.disabled = b.posts.some(({ p }) => agites.has(p.key)); m.onchange = () => changerRythme(c, b, +m.value); h.append(m);
  }
  if (v) h.after(v.lien ? v.forme ??= coller(c, v.lien) : proposer(c, b, v.moves, v.minutes));
  const par = (f, sens = 1) => b.posts.filter(({ p }) => f(p)).sort((x, y) => sens * (new Date(x.p.at) - new Date(y.p.at)));
  for (const [nom, l, cls] of [[T('To check'), par(p => ['failed', 'missing', 'sending'].includes(p.state))], [T('Next'), par(p => p.state === 'scheduled' && !p.held)], [T('In reserve'), par(p => p.state === 'scheduled' && p.held).sort((x, y) => x.x.file.localeCompare(y.x.file))], [T('Online'), par(p => p.state === 'published', -1), 'reste']]) if (l.length) r.append(lot(nom, `${b.cle} ${nom}`, cartes(l), cls));
  return s;
}
function bandes(c) {
  const l = new Map();
  for (const x of c.clips) for (const p of x.posts) {
    if (p.state === 'cancelled') continue; const cle = `${p.platform} ${p.account_id || p.account || ''}`;
    if (!l.has(cle)) l.set(cle, { cle, reseau: p.platform, compte: p.account_id, nom: p.account || (p.by_hand ? T('Posted without Shorty') : ''), posts: [] }); l.get(cle).posts.push({ x, p });
  }
  return [...l.values()].sort((x, y) => Object.keys(RESEAUX).indexOf(y.reseau) - Object.keys(RESEAUX).indexOf(x.reseau) || !x.compte - !y.compte);
}
/* Ce que la page montre pour une campagne. */
function poserPosts(c) {
  const libres = c.clips.filter(x => x.stages.includes('todo') && !x.posts.some(p => ['failed', 'missing'].includes(p.state))), l = bandes(c).map(b => poserBande(c, b));
  if (libres.length) {
    const s = el('section', 'bande-k libres'), v = volets.libres; if (v) s.append(v.forme ??= coller(c, v.lien)); const r = el('div', 'lots'); r.append(lot(T('Without a post'), 'libres', libres.map(x => cartePost(c, x, null, 'libres')), grands.has('libres') || !l.length ? 'reste' : 'reste petits')); s.append(r); l.push(s);
  }
  return l;
}
/* Refaire la page garde ce que l'on faisait défiler et le bouton où l'on était. */
function garderPlace(refaire) {
  const files = new Map($$('#registre [data-file]').map(f => [f.dataset.file, f.scrollLeft])), a = document.activeElement?.closest('#registre') && document.activeElement, ou = a?.closest('[data-cle]')?.dataset.cle, quoi = a?.dataset.geste;
  refaire(); $$('#registre [data-file]').forEach(f => { f.scrollLeft = files.get(f.dataset.file) || 0; }); mesurer();
  if (a?.isConnected) a.focus({ preventScroll: true });
  else if (ou) { const k = $$('#registre [data-cle]').find(e => e.dataset.cle === ou), g = k && ($$('[data-geste]', k).find(e => e.dataset.geste === quoi) || k.querySelector('.go,.carte')); g?.focus({ preventScroll: true }); }
  battre();
}
const mesurer = () => $$('#registre .lot').forEach(l => { const f = l.querySelector('.file'); l.querySelector('.tout-voir').hidden = !l.matches('.grand,.petits') && f.scrollWidth <= f.clientWidth + 1; });
addEventListener('resize', attente(mesurer, 200));
/* Le compte à rebours ne tourne que s'il y a un départ à l'écran. */
let pouls;
function battre() {
  clearTimeout(pouls); const l = $$('#registre .compte'); if (!l.length) return; let refaire = false;
  for (const t of l) { const s = Math.ceil((new Date(t.dataset.at) - Date.now()) / 1000); t.textContent = T('In {time}', { time: temps(Math.max(0, s)) }); refaire ||= s <= 0 || s * 1000 <= SANS_RETOUR && !!t.parentNode.querySelector('.go'); }
  if (refaire) poserCampagnes(); else pouls = setTimeout(battre, 1000);
}
