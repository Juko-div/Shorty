/* Les vidéos à monter : celles de input, de experiments/inputs et des dossiers de campagne. */
let SOURCES = [], dossier = T('All'), essaisSources = 0, relireSources;
const TOUTES = T('All'), enSource = s => {
  const v = { titre: s.title, chemin: s.file, date: s.date, duree: s.duration, taille: s.size, octets: s.bytes, teinte: s.tint, legende: '', vignette: s.picture && adresse(s.picture), video: `${adresse(s.file)}?t=${Math.round(s.date)}` };
  return { id: s.id, source: true, campagne: s.folder ? s.folder.replace(/_/g, ' ').replace(/^./, l => l.toUpperCase()) : T(s.trial ? 'Tests' : 'Videos'), versions: [v], ...v };
};
const poids = o => o >= 1e9 ? `${virgule((o / 1e9).toFixed(1))} ${LANGUE === 'fr' ? 'Go' : 'GB'}` : `${Math.max(1, Math.round(o / 1e6))} ${LANGUE === 'fr' ? 'Mo' : 'MB'}`;
/* Une source garde sa forme : chaque rangée se remplit, les images d'une rangée ont la même hauteur. */
function poserSources() {
  const noms = [...new Set(SOURCES.map(s => s.campagne))]; if (!noms.includes(dossier)) dossier = TOUTES;
  $('#nb-sources').textContent = SOURCES.length || ''; $('#vide-sources').hidden = SOURCES.length > 0;
  $('#dossiers').replaceChildren(...(noms.length > 1 ? [TOUTES, ...noms] : []).map(n => {
    const b = el('button', '', `${net(n)}<i>${n === TOUTES ? SOURCES.length : SOURCES.filter(s => s.campagne === n).length}</i>`); b.setAttribute('aria-pressed', n === dossier);
    b.onclick = () => { dossier = n; poserSources(); $('#v-sources').scrollTop = 0; if (!calme) gsap.fromTo('#sources .pose', { opacity: 0, y: 8 }, { opacity: 1, y: 0, duration: .25, stagger: .015, ease: 'power2.out', clearProps: 'opacity,transform' }); }; return b;
  }));
  $('#sources').replaceChildren(...noms.filter(n => dossier === TOUTES || n === dossier).map(n => {
    const r = el('section', 'rayon', `<h2>${net(n)}</h2><div class="rangee"></div>`);
    r.lastChild.append(...SOURCES.filter(s => s.campagne === n).map(s => { const c = carte(s), f = forme(s); c.style.setProperty('--forme', f); return c; })); return r;
  }));
}
async function lireSources(annoncer) {
  clearTimeout(relireSources); let l; try { l = (await moteur({ demande: 'sources' })).map(enSource); } catch (e) { return annonce(enClair(e)); }
  const connues = new Set(SOURCES.map(s => s.id)), neuves = l.filter(s => !connues.has(s.id));
  if (JSON.stringify(l) !== JSON.stringify(SOURCES)) { SOURCES = l; poserSources(); curseur(true); }
  if (annoncer === true && neuves.length) annonce(neuves.length > 1 ? T('{n} new source videos', { n: neuves.length }) : T('New source video: {name}', { name: neuves[0].titre }));
  if (l.some(s => !s.vignette) && essaisSources++ < 20) relireSources = setTimeout(lireSources, 1500); else essaisSources = 0;
}
window.__TAURI__.event.listen('sources', () => { essaisSources = 0; lireSources(true); });
