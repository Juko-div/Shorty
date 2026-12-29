/* La page Campagnes : une ligne par campagne. La page de chacune est dans posts.js. Tout vient du registre de Shorty, Schedchie n'est pas interrogé ici. */
let CAMPAGNES = [], ouverte = null;
const RESEAUX = { tiktok: 'TikTok', instagram: 'Instagram', youtube: 'YouTube' };
const nombre = (c, e) => c.clips.filter(x => x.stages.includes(e)).length;
const liensDe = c => [...new Set(c.clips.flatMap(x => x.posts).filter(p => p.url && !p.private).map(p => p.url))];

async function copier(texte, dit) {
  try { await navigator.clipboard.writeText(texte); } catch { return annonce(T('Could not copy the link')); } annonce(dit);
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
    f.remove(); volets = {}; await lireCampagnes(); poserCampagnes(); annonce(T('Link saved'), () => retirer(c, r));
  };
  i.onkeydown = e => { if (e.key === 'Escape') { e.stopPropagation(); f.remove(); volets = {}; poserCampagnes(); } }; return f;
}
function ligneCampagne(c) {
  const i = c.clips.find(x => x.picture), bilan = Object.entries(NOMS_ETAPES).map(([e, nom]) => [e, nom, nombre(c, e)]).filter(x => x[2]);
  const b = el('button', 'camp', `<span class="affiche">${i ? `<img src="${adresse(i.picture)}" alt="" draggable="false">` : ''}</span><span class="quoi"><b>${net(c.name)}</b><span class="bilan">${c.paused ? `<span class="etat" data-ton="pause">${T('Paused')}</span>` : ''}${bilan.map(([e, nom, n]) => `<span class="etat" data-ton="${{ todo: '', reserve: 'scheduled' }[e] ?? e}">${n} ${net(nom[n > 1 ? 2 : 1])}</span>`).join('')}</span></span><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M6 3l5 5-5 5"/></svg>`);
  b.onclick = () => ouvrirCampagne(c.name); return b;
}
function ouvrirCampagne(nom) {
  ouverte = nom; volets = {}; heureOuverte = null; poserCampagnes(); $('#v-campagnes').scrollTop = 0; $('#campagnes-retour').focus({ preventScroll: true }); releverVues();
  if (!calme) gsap.fromTo('#registre>*', { opacity: 0, y: 10 }, { opacity: 1, y: 0, duration: .28, stagger: .02, ease: 'power2.out', clearProps: 'opacity,transform' });
}
function poserCampagnes() {
  const c = CAMPAGNES.find(x => x.name === ouverte); if (!c) ouverte = null; const liens = c ? liensDe(c) : [];
  $('#campagnes-titre').textContent = c ? c.name : T('Campaigns'); $('#campagnes-retour').hidden = !c; $('#v-campagnes').classList.toggle('dedans', !!c);
  $('#campagnes-liens').hidden = !liens.length; $('#campagnes-liens span').textContent = T('Copy all links ({n})', { n: liens.length }); $('#campagnes-liens').onclick = () => copier(liens.join('\n'), T('{n} links copied', { n: liens.length }));
  poserPause(c); const vide = $('#vide-campagnes'); vide.hidden = c ? !c.unreadable : CAMPAGNES.length > 0;
  vide.textContent = T(c ? 'Shorty cannot read the posts of this campaign. Ask it to repair the registry.' : 'No campaign yet. It shows up here with its first clips.');
  garderPlace(() => $('#registre').replaceChildren(...(c ? poserPosts(c) : CAMPAGNES.map(ligneCampagne))));
}
/* Quand deux lectures se croisent, chacune s'applique, sauf si une plus récente l'a déjà fait : après un changement, on voit toujours son effet. */
let tourCampagnes = 0, tourLu = 0;
async function lireCampagnes() {
  const moi = ++tourCampagnes, page = $('#v-campagnes'); page.classList.toggle('attend', !CAMPAGNES.length); let l;
  try { l = await moteur({ demande: 'campaigns' }); } catch (e) { return annonce(enClair(e)); } finally { page.classList.remove('attend'); }
  if (moi < tourLu) return; tourLu = moi; const change = JSON.stringify(l) !== JSON.stringify(CAMPAGNES);
  if (!change && $('#registre').children.length) return; CAMPAGNES = l;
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
