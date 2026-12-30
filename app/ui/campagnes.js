/* La page Campagnes : une ligne par campagne. La page de chacune est dans posts.js. Tout vient du registre de Shorty, Schedchie n'est pas interrogé ici. */
let CAMPAGNES = [], ouverte = null;
const RESEAUX = { tiktok: 'TikTok', instagram: 'Instagram', youtube: 'YouTube' };
const nombre = (c, e) => c.clips.filter(x => x.stages.includes(e)).length;

async function copier(texte, dit) {
  try { await navigator.clipboard.writeText(texte); } catch { return annonce(T('Could not copy the link')); } annonce(dit);
}
/* La barre d'une campagne ou d'un compte : chaque clip y est une fois, à son étape la plus avancée. */
const PARTS = ['posted', 'scheduled', 'reserve', 'failed', 'todo'], dansPart = x => PARTS.find(e => x.stages.includes(e)) || 'todo';
const compter = (l, f) => { const n = {}; for (const x of l) n[f(x)] = (n[f(x)] || 0) + 1; return n; };
const ditPart = (e, n) => `${n} ${NOMS_ETAPES[e][n > 1 ? 2 : 1]}`;
const jauge = n => `<span class="jauge" aria-hidden="true">${PARTS.filter(e => n[e]).map(e => `<i data-ton="${e}" style="flex-grow:${n[e]}"></i>`).join('')}</span>`;
/* Le dernier post mis en ligne, pour ranger les campagnes et les comptes : le plus récent en tête. */
const dernierPost = posts => posts.filter(p => p.state === 'published').map(p => p.at || '').sort().at(-1) || '', recents = (l, posts) => [...l].sort((x, y) => dernierPost(posts(y)).localeCompare(dernierPost(posts(x))));
const FLECHE = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M2 8h11.5M9 3.5L13.5 8 9 12.5"/></svg>';
function ligneCampagne(c) {
  const mots = c.name.trim().split(/\s+/), fin = mots.pop(); // La flèche ne quitte jamais le dernier mot.
  const i = c.clips.find(x => x.picture), n = compter(c.clips, dansPart), total = c.clips.length, rates = nombre(c, 'failed'), suivant = partants(c).map(p => p.at).sort()[0];
  const b = el('button', 'camp', `<span class="affiche">${i ? `<img src="${adresse(i.picture)}" alt="" draggable="false">` : ''}</span><span class="quoi"><b>${net(mots.join(' '))} <span>${net(fin)}${FLECHE}</span></b>${total ? jauge(n) : ''}<span class="bilan">${c.paused ? `<span class="etat" data-ton="pause">${T('Paused')}</span>` : ''}<span class="tous">${net(T(total > 1 ? '{n} clips' : '{n} clip', { n: total }))}</span>${PARTS.map(e => [e, e === 'failed' ? rates : n[e]]).filter(x => x[1]).map(([e, k]) => `<span class="etat" data-ton="${e}">${net(ditPart(e, k))}</span>`).join('')}<span class="part"></span></span></span>`);
  /* Au survol d'une part : son poids, et le prochain départ. Les autres s'effacent. */
  const viser = ton => { const k = ton === 'failed' ? rates : n[ton]; b.classList.toggle('vise', !!k); $$('[data-ton]', b).forEach(e => e.classList.toggle('vu', e.dataset.ton === ton)); b.querySelector('.part').textContent = !k ? '' : T('{n}% of the clips', { n: Math.round(k / total * 100) }) + (ton === 'scheduled' && suivant ? `, ${T('next one: {hour}', { hour: depart(suivant) })}` : ton === 'reserve' ? `, ${T('ready, you choose when they leave')}` : ton === 'todo' ? `, ${T('nothing planned for them')}` : ''); };
  b.onpointerover = e => viser(e.target.closest('[data-ton]')?.dataset.ton); b.onpointerleave = () => viser(); b.dataset.nom = c.name; b.onclick = () => ouvrirCampagne(c.name); return b;
}
function ouvrirCampagne(nom) {
  ouverte = nom; soumissionVue = false; compteVu = ''; volets = {}; retirerDepart(); poserCampagnes(); $('#v-campagnes').scrollTop = 0; $('#campagnes-retour').focus({ preventScroll: true }); releverVues();
  if (!calme) gsap.fromTo('#registre>*', { opacity: 0, y: 10 }, { opacity: 1, y: 0, duration: .28, stagger: .02, ease: 'power2.out', clearProps: 'opacity,transform' });
}
function poserCampagnes() {
  const c = CAMPAGNES.find(x => x.name === ouverte); if (!c) ouverte = null;
  $('#campagnes-titre').textContent = c ? c.name : T('Campaigns'); $('#campagnes-retour').hidden = !c; $('#v-campagnes').classList.toggle('dedans', !!c);
  poserPause(c); poserSoumission(c); poserCompte(c); const vide = $('#vide-campagnes'); vide.hidden = c ? !c.unreadable : CAMPAGNES.length > 0;
  vide.textContent = T(c ? 'Shorty cannot read the posts of this campaign. Ask it to repair the registry.' : 'No campaign yet. It shows up here with its first clips.');
  garderPlace(() => $('#registre').replaceChildren(...(c ? poserPosts(c) : recents(CAMPAGNES, x => x.clips.flatMap(y => y.posts)).map(ligneCampagne)))); suivreDepart(c);
  if (etat.vue === 'campagnes' && poserCampagnes.ici !== ouverte) { poserCampagnes.ici = ouverte; choixIa(); bouton(); placer(); } // La boîte parle à la campagne ouverte.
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
$('#campagnes-retour').onclick = () => { const nom = ouverte; ouverte = null; poserCampagnes(); $('#v-campagnes').scrollTop = 0; $$('#registre .camp').find(b => b.dataset.nom === nom)?.focus({ preventScroll: false }); };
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
