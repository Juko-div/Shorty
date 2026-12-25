/* Ouverture : où sont les médias, les données de l'essai, puis l'interface.
   Étape 0 : les clips et les images viennent de la maquette. L'étape 1 les remplace par les vraies sorties. */
const { convertFileSrc, invoke } = window.__TAURI__.core;
window.RACINE = convertFileSrc(window.SHORTY.maison) + '/';
window.MEDIA = RACINE + 'output/maquette_studio/';
window.moteur = demande => invoke('moteur', { demande });

const ecran = window.__TAURI__.window.getCurrentWindow();
for (const [cls, geste] of [['min', 'minimize'], ['max', 'toggleMaximize'], ['fer', 'close']]) document.querySelector(`.barre .${cls}`).onclick = () => ecran[geste]();

document.head.append(Object.assign(document.createElement('style'), { textContent: [[400, 'Roman'], [500, 'Mediu']].map(([g, f]) => `@font-face{font-family:Haas;font-weight:${g};src:url("${RACINE}assets/fonts/NeueHaasDisplay${f}.ttf")}`).join('') }));

/* Les fichiers de données s'écrivent « window.NOM=[…]; ». On les lit sans les exécuter. */
async function donnees(fichier) {
  const r = await fetch(MEDIA + fichier); if (!r.ok) throw new Error(`${fichier} introuvable`);
  for (const [, nom, liste] of (await r.text()).matchAll(/window\.(\w+)=(\[[^]*?\]);(?=\s*(?:window\.|$))/g)) window[nom] = JSON.parse(liste);
}
const script = (src, type) => new Promise((ok, non) => document.body.append(Object.assign(document.createElement('script'), { src, type: type || '', onload: ok, onerror: () => non(new Error(`${src} introuvable`)) })));

(async () => {
  try {
    await Promise.all(['clips.js', 'images.js', 'sons.js'].map(donnees));
    [...SFX, ...MUSIQUES].forEach(s => { s.src = RACINE + encodeURI(s.src.replace(/^(\.\.\/)+/, '')); });
    await script('donnees.js'); await script('apercus.js', 'module'); await script('app.js');
    ecranPret();
    moteur({ demande: 'styles' }).catch(() => {}); // Le moteur Python s'échauffe pendant qu'on regarde la galerie.
  } catch (e) {
    document.querySelector('#heros h1').textContent = 'Les clips de l’essai sont introuvables';
    document.querySelector('#v-accueil').classList.add('active'); document.querySelector('#boite').hidden = true;
    document.querySelector('#heros').append(Object.assign(document.createElement('p'), { textContent: `${e.message}. Dossier lu : ${SHORTY.maison}` }));
  }
})();
/* L'heure de la première image visible, pour mesurer l'ouverture. */
function ecranPret() { requestAnimationFrame(() => requestAnimationFrame(() => { window.PRET = Date.now(); })); }
