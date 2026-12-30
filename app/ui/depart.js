/* Ouverture : où est Shorty, ses sorties, puis l'interface. */
const { convertFileSrc, invoke } = window.__TAURI__.core;
window.RACINE = convertFileSrc(window.SHORTY.maison) + '/';
window.moteur = demande => invoke('moteur', { demande });

/* La fenêtre s'ouvre à la bonne couleur, sur le seul mot « Shorty ». L'application n'apparaît qu'une fois en place. */
document.documentElement.dataset.theme = reglages.theme || 'sombre'; traduirePage();
setTimeout(() => invoke('pret', { sombre: reglages.theme !== 'clair', plein: reglages.plein === true }), 40);

const ecran = window.__TAURI__.window.getCurrentWindow();
for (const [cls, geste] of [['min', 'minimize'], ['max', 'toggleMaximize'], ['fer', 'close']]) document.querySelector(`.barre .${cls}`).onclick = () => ecran[geste]();

document.head.append(Object.assign(document.createElement('style'), { textContent: [['Haas', 400, 'NeueHaasDisplayRoman'], ['Haas', 500, 'NeueHaasDisplayMediu'], ['Belgiano', 400, 'BelgianoSerif-Regular']].map(([nom, g, f]) => `@font-face{font-family:${nom};font-weight:${g};src:url("${RACINE}assets/fonts/${f}.ttf")}`).join('') }));

/* Les sorties de Shorty. La dernière liste connue s'affiche tout de suite, la vraie la remplace. */
const CONNUES = 'sorties ' + SHORTY.maison;
const adresse = f => RACINE + f.split('/').map(encodeURIComponent).join('/');
const enClips = l => l.map(c => {
  const versions = c.versions.map(v => ({ numero: v.number, titre: v.title, legende: v.caption, duree: v.duration, date: v.date, chemin: v.file, montage: v.montage, teinte: v.tint,
    vignette: v.picture && adresse(v.picture), video: `${adresse(v.file)}?t=${Math.round(v.date)}` }));
  return { id: c.id, campagne: c.trial ? T('Tests') : c.campaign, essai: c.trial, versions, ...versions[0] };
});
window.lireSorties = async () => { const l = await moteur({ demande: 'outputs' }); try { localStorage[CONNUES] = JSON.stringify(l); } catch {} return enClips(l); };
const sortiesConnues = () => { try { return enClips(JSON.parse(localStorage[CONNUES])); } catch { return null; } };
const script = (src, type) => new Promise((ok, non) => document.body.append(Object.assign(document.createElement('script'), { src, type: type || '', onload: ok, onerror: () => non(new Error(T('{name} not found', { name: src }))) })));

(async () => {
  try {
    window.CLIPS = sortiesConnues();
    CLIPS ??= await lireSorties();
    await script('donnees.js'); await script('apercus.js', 'module'); await script('ia.js'); await script('sources.js'); await script('app.js'); await script('bibliotheque.js'); await script('choix.js'); await script('campagnes.js'); await script('posts.js'); await script('quand.js'); await script('soumission.js'); await script('ajouts.js'); await script('fil.js');
    await deployer(); ecranPret();
  } catch (e) {
    document.querySelector('#lever').remove(); document.querySelector('#heros h1').textContent = T('Shorty cannot find its files');
    document.querySelector('#v-accueil').classList.add('active'); document.querySelector('#boite').hidden = true;
    document.querySelector('#heros').append(Object.assign(document.createElement('p'), { textContent: T('{problem}. Folder read: {folder}', { problem: enClair(e), folder: SHORTY.maison }) }));
  }
})();
/* L'heure de la première image visible, pour mesurer l'ouverture. */
function ecranPret() { requestAnimationFrame(() => requestAnimationFrame(() => { window.PRET = Date.now(); })); }
