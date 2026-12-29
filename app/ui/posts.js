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
const vues = n => T(n === 1 ? '1 view' : n ? '{n} views' : 'No views', { n: n.toLocaleString(LANGUE === 'fr' ? 'fr-FR' : 'en-GB') });
/* D'où vient un chiffre : son heure de relevé, et pourquoi il n'est pas plus récent. */
const releve = (c, compte) => { const r = c.read?.[compte]; return !r ? '' : (r.at ? T('Read at {hour}', { hour: depart(r.at) }) : '') + (r.error ? ` · ${T('Schedchie did not answer. {text}', { text: r.error })}` : ''); };
/* Un numéro de fichier, « 18 Bails Out », ne dit rien du clip. */
const nomClip = x => /(^|\/)\d\d[ _][^/]*$/.test(x.file) ? x.title.replace(/^\d\d (?=\S)/, '') : x.title;

/* ---------- Déplacer ---------- */
const REFUS_POST = { left: T('This post is already leaving or online'), gone: T('This post is no longer in Schedchie'), too_soon: T('Choose an hour at least 3 minutes away'), busy: T('Another change is under way, try again'), paused: T('This campaign is paused'), double: T('This clip already has another post on this account') };
/* Lance un lot de déplacements et attend sa fin. Rend le premier refus, ou rien. */
async function suivreLot(cles, demande, dit) {
  if (cles.some(k => agites.has(k))) return { why: 'busy' }; // Un double clic.
  cles.forEach(k => agites.add(k)); poserCampagnes(); let r;
  try { const number = await moteur(demande); while (!(r = await moteur({ demande: 'steered', number })).over) await new Promise(ok => setTimeout(ok, 300)); } catch (e) { r = { refused: [{ message: enClair(e) }] }; }
  await lireCampagnes(); cles.forEach(k => agites.delete(k)); poserCampagnes();
  const [x] = r.refused; if (!x) { if (dit) annonce(dit); return null; }
  annonce(REFUS_POST[x.why] || T(x.stop ? 'Schedchie did not confirm the change. {text}' : 'Not changed. {text}', { text: x.message || '' })); return x;
}
const deplacer = (c, moves, rhythm, dit) => suivreLot(moves.map(m => m.key), { demande: 'steer', campaign: c.id, moves, rhythm }, dit);
async function publier(c, p) { const lieu = p.held || p.state !== 'scheduled' ? 'reserve' : p.at; if (!await deplacer(c, [{ key: p.key, when: 'now' }])) avant.set(p.key, lieu); }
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
  const heureDe = () => c.paused || plus.append(geste(T(p.held ? 'Give an hour' : 'Change the hour'), () => choisirHeure(c, p))), reserve = () => c.paused || plus.append(geste(T('In reserve'), () => deplacer(c, [{ key: p.key, when: 'reserve' }], null, T('In reserve, it leaves when you say so'))));
  if (!p) { if (x.gone) dire(T('The video file is gone')); else if (c.id) lien(); }
  else if (agites.has(p.key)) dire(T('One moment…'), 'agite');
  else if (part(p)) {
    const reste = new Date(p.at) - Date.now(); marque(T('Going out'));
    if (reste > 0) { const t = el('p', 'compte'); t.dataset.at = p.at; pied.append(t); } else dire(T('The link follows'));
    if (reste > SANS_RETOUR && !c.paused) pied.append(geste(T('Undo'), () => annuler(c, p), 'go doux'));
  } else if (p.state === 'scheduled') {
    if (p.unsure) dire(T('Schedchie has not confirmed yet')); if (!p.held) marque(depart(p.at)); heureDe(); if (!p.held) reserve(); if (!c.paused) pied.append(geste(T(p.held ? 'Publish' : 'Publish now'), () => publier(c, p), p.held ? 'go' : 'go doux'));
  } else if (p.state === 'failed') { marque(T('Failed')); dire(p.error || '', 'raison-k'); pied.lastChild.title = p.error || ''; if (!p.by_hand && !c.paused) { heureDe(); reserve(); pied.append(geste(T('Publish again'), () => publier(c, p), 'go doux')); } }
  else if (p.state !== 'published') dire(T(p.state === 'sending' ? 'Being checked' : 'Not found in Schedchie'));
  else {
    if (p.private) marque(T('Private trial')); else if (p.views != null) { marque(vues(p.views)); b.firstChild.lastChild.title = releve(c, p.account_id); } dire(age(p.at)); pied.lastChild.title = dateDe(new Date(p.at));
    if (p.url) { plus.append(geste(T('Open'), () => invoke('ouvrir_lien', { url: p.url }).catch(e => annonce(enClair(e))))); const l = geste(T('Copy link'), () => copier(p.url, T('Link copied'))); plus.append(l); } else dire(T(p.no_link ? 'Copy its link from TikTok' : 'Link on its way'));
    if (p.by_hand) plus.append(geste(T('Remove this link'), () => retirer(c, p, true))); if (!x.gone && c.id) lien();
  }
  if (p && heureOuverte?.cle === p.key && ['scheduled', 'failed'].includes(p.state) && !agites.has(p.key) && !part(p) && !c.paused) pied.replaceChildren(heureOuverte.f);
  const im = el('div', 'im'); im.append(b); if (plus.children.length && !agites.has(p?.key)) im.append(plus); k.append(im, el('h3', '', net(nomClip(x))), pied); k.querySelector('h3').title = x.title; return k;
}

/* ---------- Une bande ---------- */
function lot(nom, cle, cartes, cls = '') {
  const l = el('div', `lot ${cls}`), t = el('h3', 'dit-lot', `${net(nom)}<i>${cartes.length}</i>`), f = el('div', 'file'), v = geste(T(grands.has(cle) ? 'Show less' : 'Show all'), () => { grands.delete(cle) || grands.add(cle); poserCampagnes(); }, 'tout-voir');
  l.classList.toggle('grand', grands.has(cle)); f.dataset.file = cle; f.append(...cartes); t.append(v); l.append(t, f); return l;
}
/* Les heures proposées, avant que rien ne bouge. */
const listeHeures = (c, moves) => {
  const noms = new Map(c.clips.flatMap(x => x.posts.map(p => [p.key, { x, p }])));
  return el('ol', '', moves.map(m => { const { x, p } = noms.get(m.key) || {}; return `<li>${x?.picture ? `<img src="${adresse(x.picture)}" alt="">` : ''}<span>${net(x ? nomClip(x) : '')}<i>${p ? RESEAUX[p.platform] : ''}</i></span><time>${net(depart(m.when))}</time></li>`; }).join(''));
};
function proposer(c, b, moves, minutes) {
  const v = el('div', 'propose'), appliquer = geste(T('Apply'), async () => { volets = {}; const x = await deplacer(c, moves, { [b.compte]: minutes }, T('Rhythm changed')); if (x?.why === 'too_soon') { await changerRythme(c, b, minutes); annonce(T('Those hours were too close, here are new ones')); } }, 'plein');
  v.append(el('p', '', net(minutes ? T('{rhythm}: here are the new hours. Nothing has moved yet.', { rhythm: rythme(minutes) }) : T('{n} posts go into reserve. Each one leaves when you say so.', { n: moves.length }))));
  if (minutes) v.append(listeHeures(c, moves));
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
    m.setAttribute('aria-label', T('Rhythm of {name}', { name: b.nom || RESEAUX[b.reseau] })); m.dataset.geste = 'rythme'; m.disabled = !!c.paused || b.posts.some(({ p }) => agites.has(p.key)); m.onchange = () => changerRythme(c, b, +m.value); h.append(m);
  }
  const lues = b.posts.filter(({ p }) => p.views != null && !p.private), total = lues.reduce((n, { p }) => n + p.views, 0);
  if (lues.length) { const t = el('span', 'total', net(vues(total))); t.title = [T('Total of this campaign on this account'), releve(c, b.compte)].filter(Boolean).join(' · '); h.append(t); }
  if (v) h.after(v.lien ? v.forme ??= coller(c, v.lien) : proposer(c, b, v.moves, v.minutes));
  const par = (f, sens = 1) => b.posts.filter(({ p }) => f(p)).sort((x, y) => sens * (new Date(x.p.at) - new Date(y.p.at)));
  for (const [nom, l, cls] of [[T('To check'), par(p => ['failed', 'missing', 'sending'].includes(p.state))], [T('Next'), par(p => p.state === 'scheduled' && !p.held)], [T('In reserve'), par(p => p.state === 'scheduled' && p.held).sort((x, y) => x.x.file.localeCompare(y.x.file))], [T('Online'), par(p => p.state === 'published', -1), 'reste']]) if (l.length) r.append(lot(nom, `${b.cle} ${nom}`, cartes(l), cls));
  return s;
}

/* ---------- Pause ---------- */
const clePause = c => `pause ${c.id}`, partants = c => c.clips.flatMap(x => x.posts).filter(p => p.unsure || p.state === 'scheduled' && !p.held && new Date(p.at) > Date.now()); // Dans le doute, un post peut encore partir.
function mettreEnPause(c) { volets = {}; heureOuverte = null; suivreLot([clePause(c), ...partants(c).map(p => p.key)], { demande: 'pause', campaign: c.id }, T('Paused, nothing leaves any more')); }
async function reprendre(c) {
  let moves; try { moves = await moteur({ demande: 'after_pause', campaign: c.id }); } catch (e) { return annonce(enClair(e)); }
  if (moves.length) { volets = { pause: { moves } }; poserCampagnes(); $('#v-campagnes').scrollTop = 0; $('#registre .en-pause .plein')?.focus(); } else finirPause(c, moves);
}
async function finirPause(c, moves) {
  volets = {}; const x = await suivreLot([clePause(c), ...moves.map(m => m.key)], { demande: 'resume', campaign: c.id, moves }, T('The campaign goes on'));
  if (x?.why === 'too_soon') { await reprendre(c); annonce(T('Those hours were too close, here are new ones')); }
}
/* Le bouton en haut de la page : une campagne sans aucun post à venir n'a rien à mettre en pause. */
function poserPause(c) {
  const b = $('#campagnes-pause'); b.hidden = !c?.id || !c.paused && !c.clips.some(x => x.posts.some(p => p.state === 'scheduled' || p.state === 'sending')); if (b.hidden) return;
  b.textContent = T(c.paused ? 'Resume' : 'Pause'); b.disabled = agites.size > 0 || !!(c.paused && volets.pause); b.onclick = () => c.paused ? reprendre(c) : mettreEnPause(c);
}
function bandeauPause(c) {
  const s = el('div', 'en-pause propose'), n = partants(c).length, moves = volets.pause?.moves, dire = t => s.append(el('p', '', net(t)));
  if (moves) {
    dire(T('Here are the new hours. Nothing has moved yet.')); s.append(listeHeures(c, moves));
    const g = el('div'); g.append(geste(T('Resume with these hours'), () => finirPause(c, moves), 'plein'), geste(T('Stay paused'), () => { volets = {}; poserCampagnes(); })); s.append(g);
  } else {
    s.append(el('p', '', `<b>${net(T(c.paused.since ? 'Paused since {hour}' : 'Paused', { hour: c.paused.since && dateDe(new Date(c.paused.since)) }))}</b>`)); dire(T('Nothing leaves before you resume.'));
    if (n && !agites.has(clePause(c))) { const g = el('div'); g.append(el('p', 'raison-k', net(T(n > 1 ? '{n} posts still have their hour. Shorty tries again by itself.' : '1 post still has its hour. Shorty tries again by itself.', { n }))), geste(T('Try now'), () => mettreEnPause(c))); s.append(g); }
  }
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
  if (c.paused) l.unshift(bandeauPause(c));
  if (libres.length) {
    const s = el('section', 'bande-k libres'), v = volets.libres; if (v) s.append(v.forme ??= coller(c, v.lien)); const r = el('div', 'lots'); r.append(lot(T('Without a post'), 'libres', libres.map(x => cartePost(c, x, null, 'libres')), grands.has('libres') || !l.some(e => e.matches('section')) ? 'reste' : 'reste petits')); s.append(r); l.push(s);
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
/* ---------- Vues ---------- */
/* Une demande par compte toutes les 10 minutes, seulement quand une campagne est à l'écran. Le moteur tient ce compte, la page ne fait que passer. */
const prochainReleve = new Map(); let releveEnCours = false;
const enVue = async () => !document.hidden && await ecran.isVisible() && !await ecran.isMinimized(); // Une fenêtre réduite se croit encore visible.
async function releverVues() {
  const c = ouverte && CAMPAGNES.find(x => x.name === ouverte); if (!c?.id || releveEnCours || etat.vue !== 'campagnes' || Date.now() < (prochainReleve.get(c.id) || 0)) return;
  if (!c.clips.some(x => x.posts.some(p => p.state === 'published' && p.account_id))) return;
  releveEnCours = true; let r = {};
  try {
    if (!await enVue()) return;
    const number = await moteur({ demande: 'views', campaign: c.id }); while (!(r = await moteur({ demande: 'steered', number })).over) await new Promise(ok => setTimeout(ok, 500));
    prochainReleve.set(c.id, Date.now() + (r.next || 600) * 1000); await lireCampagnes();
  } catch { prochainReleve.set(c.id, Date.now() + 600000); } finally { releveEnCours = false; }
}
setInterval(releverVues, 15000); addEventListener('focus', releverVues); document.addEventListener('visibilitychange', releverVues);
