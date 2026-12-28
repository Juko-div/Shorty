/* La page Campagnes : une ligne par campagne, puis ses clips, où ils sont postés et leurs liens. Tout vient du registre de Shorty, Schedchie n'est pas interrogé ici. */
let CAMPAGNES = [], ouverte = null, etape = 'all';
const RESEAUX = { instagram: 'Instagram', youtube: 'YouTube', tiktok: 'TikTok' };
const ETAPES = [['all', [T('All')]], ...Object.entries(NOMS_ETAPES)];
const COPIER = '<svg viewBox="0 0 16 16" aria-hidden="true"><rect x="5.5" y="5.5" width="8" height="8" rx="2"/><path d="M10.5 5.5v-1a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v4a2 2 0 0 0 2 2h1"/></svg>';
const FAIT = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3 8.5l3.2 3.2L13 4.8"/></svg>';
const quand = d => d ? new Date(d).toLocaleString(LANGUE === 'fr' ? 'fr-FR' : 'en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) : '';
const nombre = (c, e) => e === 'all' ? c.clips.length : c.clips.filter(x => x.stages.includes(e)).length;
const liensDe = c => [...new Set(c.clips.flatMap(x => x.posts).filter(p => p.url && !p.private).map(p => p.url))];

/* Ce qu'on dit d'un post : son état, et la couleur de son point. */
function dire(p) {
  if (p.state === 'published') return ['posted', T(p.private ? 'Private trial' : p.url ? 'Posted' : p.no_link ? 'Posted, copy its link from TikTok' : 'Posted, link on its way')];
  if (p.state === 'scheduled') return ['scheduled', T(new Date(p.at) > new Date() ? 'Scheduled' : 'Going out')];
  return { sending: ['scheduled', T('Being checked')], failed: ['failed', T('Failed')], missing: ['failed', T('Not found in Schedchie')], cancelled: ['', T('Removed before it went out')] }[p.state] || ['', p.state];
}
async function copier(texte, b, dit) {
  try { await navigator.clipboard.writeText(texte); } catch { return annonce(T('Could not copy the link')); }
  annonce(dit); if (!b) return; const avant = b.innerHTML; if (b.dataset.fait) return; b.dataset.fait = 1; b.innerHTML = FAIT; setTimeout(() => { b.innerHTML = avant; delete b.dataset.fait; }, 1400);
}
function lignePost(c, p) {
  const [ton, mot] = dire(p), e = el('div', 'post', `<span class="etat" data-ton="${ton}">${net(mot)}</span><span class="ou-post">${RESEAUX[p.platform]}${p.account ? `<i>${net(p.account)}</i>` : ''}</span><time>${net(quand(p.at))}</time><span class="gestes"></span>`), g = e.lastChild;
  if (p.error) e.append(el('p', 'raison', net(p.error)));
  if (p.url) {
    const o = el('button', 'lien', T('Open')), k = el('button', 'copie', COPIER);
    o.onclick = () => invoke('ouvrir_lien', { url: p.url }).catch(x => annonce(enClair(x)));
    k.title = T('Copy link'); k.setAttribute('aria-label', T('Copy link')); k.onclick = () => copier(p.url, k, T('Link copied')); g.append(o, k);
  }
  if (p.by_hand) { const r = el('button', 'copie', CROIX); r.title = T('Remove this link'); r.setAttribute('aria-label', T('Remove this link')); r.onclick = () => retirer(c, p, true); g.append(r); }
  return e;
}
/* Un clip posté sans Shorty : on colle son lien, Shorty reconnaît la plateforme. */
const REFUS_LIEN = { not_a_video: T('This is not the link of a YouTube, Instagram or TikTok video'), known_link: T('This link is already in the campaign') };
async function retirer(c, p, dire) {
  try { await moteur({ demande: 'remove_link', campaign: c.id, key: p.key }); } catch (e) { return annonce(enClair(e)); }
  await lireCampagnes(); if (dire) annonce(T('Link removed, the post stays online'));
}
function coller(c, x) {
  const f = el('form', 'coller', `<input type="text" inputmode="url" spellcheck="false" autocomplete="off" placeholder="${net(T('Paste the link of the post'))}" aria-label="${net(T('Paste the link of the post'))}"><button class="plein">${T('Save')}</button>`), i = f.firstChild;
  f.onsubmit = async e => {
    e.preventDefault(); if (!i.value.trim() || f.dataset.part) return; f.dataset.part = 1; let r;
    try { r = await moteur({ demande: 'add_link', campaign: c.id, file: x.file, url: i.value }); } catch (e) { r = { refused: enClair(e) }; }
    delete f.dataset.part; if (r.refused) { annonce(REFUS_LIEN[r.refused] || r.refused); return i.select(); }
    f.remove(); await lireCampagnes(); annonce(T('Link saved'), () => retirer(c, r));
  };
  i.onkeydown = e => { if (e.key === 'Escape') { e.stopPropagation(); poserCampagnes(); } }; return f;
}
function ligneClip(c, x) {
  const connu = !x.gone && clip(x.id), e = el('article', 'cclip'), b = el('button', 'carte', `<span class="media">${x.picture ? `<img src="${adresse(x.picture)}" alt="" loading="lazy" decoding="async" draggable="false">` : ''}</span>`);
  b.setAttribute('aria-label', T('Play {name}', { name: x.title })); b.disabled = !connu; b.dataset.id = x.id;
  b.onclick = () => ouvrir(clip(x.id), b.firstChild, $$('#registre .carte:not(:disabled)').map(y => y.dataset.id));
  const m = el('div', 'dit', `<h2>${net(x.title)}</h2>`), posts = el('div', 'posts'); posts.append(...x.posts.map(p => lignePost(c, p)));
  if (!x.posts.length) posts.append(el('div', 'post', `<span class="etat">${T('To post')}</span>`));
  if (x.gone) posts.append(el('p', 'raison', T('The video file is gone, the post stays')));
  else if (c.id) { const a = el('button', 'deja', T(x.posts.length ? 'Posted elsewhere too? Paste the link' : 'Already posted? Paste the link')); a.onclick = () => { const f = coller(c, x); a.replaceWith(f); f.firstChild.focus(); }; posts.append(a); }
  m.append(posts); e.append(b, m); return e;
}
function ligneCampagne(c) {
  const i = c.clips.find(x => x.picture), bilan = ETAPES.slice(1).map(([e, nom]) => [e, nom, nombre(c, e)]).filter(x => x[2]);
  const b = el('button', 'camp', `<span class="affiche">${i ? `<img src="${adresse(i.picture)}" alt="" draggable="false">` : ''}</span><span class="quoi"><b>${net(c.name)}</b><span class="bilan">${bilan.map(([e, nom, n]) => `<span class="etat" data-ton="${e === 'todo' ? '' : e}">${n} ${net(nom[n > 1 ? 2 : 1])}</span>`).join('')}</span></span><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M6 3l5 5-5 5"/></svg>`);
  b.onclick = () => ouvrirCampagne(c.name); return b;
}
function ouvrirCampagne(nom) {
  ouverte = nom; etape = 'all'; poserCampagnes(); $('#v-campagnes').scrollTop = 0; $('#campagnes-retour').focus({ preventScroll: true });
  if (!calme) gsap.fromTo('#registre>*', { opacity: 0, y: 10 }, { opacity: 1, y: 0, duration: .28, stagger: .02, ease: 'power2.out', clearProps: 'opacity,transform' });
}
function poserCampagnes() {
  const c = CAMPAGNES.find(x => x.name === ouverte); if (!c) ouverte = null; const liens = c ? liensDe(c) : [];
  $('#campagnes-titre').textContent = c ? c.name : T('Campaigns'); $('#campagnes-retour').hidden = !c; $('#v-campagnes').classList.toggle('dedans', !!c);
  $('#campagnes-liens').hidden = !liens.length; $('#campagnes-liens span').textContent = T('Copy all links ({n})', { n: liens.length }); $('#campagnes-liens').onclick = () => copier(liens.join('\n'), null, T('{n} links copied', { n: liens.length }));
  if (c && !nombre(c, etape)) etape = 'all';
  $('#etapes').replaceChildren(...(c ? ETAPES : []).filter(([e]) => e === 'all' || nombre(c, e)).map(([e, nom]) => {
    const b = el('button', '', `${net(nom[0])}<i>${nombre(c, e)}</i>`); b.setAttribute('aria-pressed', e === etape); b.onclick = () => { etape = e; poserCampagnes(); $('#v-campagnes').scrollTop = 0; }; return b;
  }));
  const vide = $('#vide-campagnes'); vide.hidden = c ? !c.unreadable : CAMPAGNES.length > 0;
  vide.textContent = T(c ? 'Shorty cannot read the posts of this campaign. Ask it to repair the registry.' : 'No campaign yet. It shows up here with its first clips.');
  $('#registre').replaceChildren(...(c ? c.clips.filter(x => etape === 'all' || x.stages.includes(etape)).map(x => ligneClip(c, x)) : CAMPAGNES.map(ligneCampagne)));
}
let tourCampagnes = 0;
async function lireCampagnes() {
  const moi = ++tourCampagnes, page = $('#v-campagnes'); page.classList.toggle('attend', !CAMPAGNES.length); let l;
  try { l = await moteur({ demande: 'campaigns' }); } catch (e) { return annonce(enClair(e)); } finally { page.classList.remove('attend'); }
  if (moi !== tourCampagnes) return; const change = JSON.stringify(l) !== JSON.stringify(CAMPAGNES);
  if (!change && $('#registre').children.length) return; CAMPAGNES = l;
  const saisi = $('#registre .coller input'); if (saisi?.value && !saisi.form.dataset.part && saisi.isConnected) return; // On n'efface pas un lien en train d'être collé.
  poserCampagnes();
}
$('#campagnes-retour').onclick = () => { const nom = ouverte; ouverte = null; poserCampagnes(); $('#v-campagnes').scrollTop = 0; $$('#registre .camp')[CAMPAGNES.findIndex(c => c.name === nom)]?.focus({ preventScroll: false }); };
$('#menu [data-vue=campagnes]').onclick = () => { if (ouverte) { ouverte = null; poserCampagnes(); } aller('campagnes'); };
construire.campagnes = suivi.campagnes = lireCampagnes;
/* Un clic sur une notification de Windows ouvre sa campagne. */
window.__TAURI__.event.listen('ouvrir-campagne', async e => { fermer(); aller('campagnes'); await lireCampagnes(); if (CAMPAGNES.some(c => c.name === e.payload)) ouvrirCampagne(e.payload); });
/* La fenêtre se cache au lieu de se fermer : la vidéo s'arrête, et Shorty dit une fois où il est. */
window.__TAURI__.event.listen('cachee', () => { $('#vvid').pause(); arreter(); if (!garde.cachee) { garder({ cachee: true }); invoke('rappeler'); } });
const direChoix = () => invoke('choix', { francais: LANGUE === 'fr', muet: garde.muet === true });
const poserSon = () => $$('#v-reglages [data-muet]').forEach(b => b.setAttribute('aria-pressed', (b.dataset.muet === 'oui') === (garde.muet === true)));
$$('#v-reglages [data-muet]').forEach(b => b.onclick = () => { garder({ muet: b.dataset.muet === 'oui' }); poserSon(); direChoix(); if (!garde.muet) invoke('ecouter', { echec: false }); });
$$('#v-reglages [data-ecouter]').forEach(b => b.onclick = () => invoke('ecouter', { echec: b.dataset.ecouter === 'echec' }));
poserSon(); direChoix();
for (const nom of ['publications', 'sorties']) window.__TAURI__.event.listen(nom, () => { if (faites.has('campagnes')) lireCampagnes(); });
