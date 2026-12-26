/* Ouverture : où sont les médias, les vraies sorties, puis l'interface.
   Les images des couleurs, des cadres et les sons viennent encore de la maquette, jusqu'à l'étape 2. */
const { convertFileSrc, invoke } = window.__TAURI__.core;
window.RACINE = convertFileSrc(window.SHORTY.maison) + '/';
window.MEDIA = RACINE + 'output/maquette_studio/';
window.moteur = demande => invoke('moteur', { demande });

/* La fenêtre s'ouvre à la bonne couleur, sur le seul mot « Shorty ». L'application n'apparaît qu'une fois en place. */
const reglages = (() => { try { return JSON.parse(localStorage.shorty || '{}'); } catch { return {}; } })();
document.documentElement.dataset.theme = reglages.theme || 'clair';
setTimeout(() => invoke('pret', { sombre: reglages.theme === 'sombre', plein: reglages.plein === true }), 40);

const ecran = window.__TAURI__.window.getCurrentWindow();
for (const [cls, geste] of [['min', 'minimize'], ['max', 'toggleMaximize'], ['fer', 'close']]) document.querySelector(`.barre .${cls}`).onclick = () => ecran[geste]();

document.head.append(Object.assign(document.createElement('style'), { textContent: [[400, 'Roman'], [500, 'Mediu']].map(([g, f]) => `@font-face{font-family:Haas;font-weight:${g};src:url("${RACINE}assets/fonts/NeueHaasDisplay${f}.ttf")}`).join('') }));

/* Les fichiers de données s'écrivent « window.NOM=[…]; ». On les lit sans les exécuter. */
async function donnees(fichier) {
  const r = await fetch(MEDIA + fichier); if (!r.ok) throw new Error(`${fichier} introuvable`);
  for (const [, nom, liste] of (await r.text()).matchAll(/window\.(\w+)=(\[[^]*?\]);(?=\s*(?:window\.|$))/g)) window[nom] = JSON.parse(liste);
}
/* Les sorties de Shorty. La dernière liste connue s'affiche tout de suite, la vraie la remplace. */
const CONNUES = 'sorties ' + SHORTY.maison;
const adresse = f => RACINE + f.split('/').map(encodeURIComponent).join('/');
const enClips = l => l.map(c => {
  const versions = c.versions.map(v => ({ numero: v.number, titre: v.title, legende: v.caption, duree: v.duration, date: v.date, chemin: v.file, montage: v.montage, teinte: v.tint,
    vignette: v.picture && adresse(v.picture), video: `${adresse(v.file)}?t=${Math.round(v.date)}` }));
  return { id: c.id, campagne: c.campaign, essai: c.trial, versions, ...versions[0] };
});
window.lireSorties = async () => { const l = await moteur({ demande: 'outputs' }); try { localStorage[CONNUES] = JSON.stringify(l); } catch {} return enClips(l); };
const sortiesConnues = () => { try { return enClips(JSON.parse(localStorage[CONNUES])); } catch { return null; } };
const script = (src, type) => new Promise((ok, non) => document.body.append(Object.assign(document.createElement('script'), { src, type: type || '', onload: ok, onerror: () => non(new Error(`${src} introuvable`)) })));

(async () => {
  try {
    window.CLIPS = sortiesConnues();
    await Promise.all([...['images.js', 'sons.js'].map(donnees), CLIPS ? null : lireSorties().then(l => { CLIPS = l; })]);
    [...SFX, ...MUSIQUES].forEach(s => { s.src = RACINE + encodeURI(s.src.replace(/^(\.\.\/)+/, '')); });
    await script('donnees.js'); await script('apercus.js', 'module'); await script('ia.js'); await script('sources.js'); await script('app.js'); await script('fil.js');
    await deployer(); ecranPret();
  } catch (e) {
    document.querySelector('#lever').remove(); document.querySelector('#heros h1').textContent = 'Shorty ne trouve pas ses fichiers';
    document.querySelector('#v-accueil').classList.add('active'); document.querySelector('#boite').hidden = true;
    document.querySelector('#heros').append(Object.assign(document.createElement('p'), { textContent: `${e.message}. Dossier lu : ${SHORTY.maison}` }));
  }
})();
/* L'heure de la première image visible, pour mesurer l'ouverture. */
function ecranPret() { requestAnimationFrame(() => requestAnimationFrame(() => { window.PRET = Date.now(); })); }
