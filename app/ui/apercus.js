/* Aperçus des sous-titres. Shorty écrit le vrai fichier ASS, libass le dessine ici comme au rendu.
   Un seul moteur de dessin sert toutes les cartes : il dessine à l'écart, puis on copie l'image dans la carte. */
import JASSUB from './lib/jassub/jassub.js';

const LARGE = 1080, HAUT = 1920, PAS = 0.34;
const ici = f => new URL(`./lib/jassub/${f}`, import.meta.url).href;
const image = () => new Promise(requestAnimationFrame);
const SECOURS = 'Inter-Bold.ttf'; // Pour une lettre absente de la police du style.
let dessin, cadre, chargees = new Set(), piste = null, file = Promise.resolve(), restent = 0;

/* La lecture s'arrête avec le dernier texte, sans image vide à la fin. */
const fin = ass => Math.max(...[...ass.matchAll(/^Dialogue: \d+,[^,]+,(\d+):(\d+):([\d.]+)/gm)].map(([, h, m, s]) => h * 3600 + m * 60 + +s), 0);

/* Une seule tâche à la fois sur le moteur de dessin. */
const tour = f => (file = file.then(f, f));

async function preparer(polices, ass, w, h) {
  const neuves = [...polices, SECOURS].filter(p => !chargees.has(p)).map(p => { chargees.add(p); return `${RACINE}assets/fonts/${encodeURIComponent(p)}`; });
  if (!dessin) {
    cadre = Object.assign(document.createElement('canvas'), { ariaHidden: 'true' }); cadre.style.cssText = `position:fixed;left:0;top:0;width:${w}px;height:${h}px;opacity:0;pointer-events:none;z-index:-1`; document.body.append(cadre);
    dessin = new JASSUB({ canvas: cadre, subContent: ass, fonts: neuves, defaultFont: 'inter', queryFonts: false, workerUrl: ici('worker.js'),
      wasmUrl: ici('jassub-worker-modern.wasm'), modernWasmUrl: ici('jassub-worker-modern.wasm'), wasmWorkerUrl: ici('jassub-worker-modern.js'), modernWasmWorkerUrl: ici('jassub-worker-modern.js') });
    await dessin.ready; await dessin.renderer._setColorSpace('bt709', false); return; // Les couleurs d'une vraie vidéo, comme dans le rendu de Shorty.
  }
  if (neuves.length) await dessin.renderer.addFonts(neuves);
  if (cadre.clientWidth !== w || cadre.clientHeight !== h) { cadre.style.width = w + 'px'; cadre.style.height = h + 'px'; }
}
async function poser(a, t) {
  await preparer(a.polices, a.ass, a.w, a.h);
  if (piste !== a.ass) { await dessin.renderer.setTrack(a.ass); piste = a.ass; }
  await dessin.manualRender({ expectedDisplayTime: performance.now(), width: LARGE, height: HAUT, mediaTime: Math.max(0.001, t) }, true);
}
function copier(a) {
  const c = a.toile; if (c.width !== cadre.width || c.height !== cadre.height) { c.width = cadre.width; c.height = cadre.height; }
  const x = c.getContext('2d'); x.clearRect(0, 0, c.width, c.height); x.drawImage(cadre, 0, 0);
}

/* Même forme que la maquette : repos(), restart(), isActive(), kill(). */
window.composer = (scene, style, phrase, fort, fond) => {
  const a = { toile: document.createElement('canvas'), ass: null, polices: [], w: scene.clientWidth, h: scene.clientHeight, duree: 0, mort: false, joue: false };
  a.toile.style.cssText = 'position:absolute;inset:0;width:100%;height:100%'; scene.replaceChildren(a.toile);
  const dernier = fort >= phrase.trim().split(/\s+/).length - 1;
  const calme = Math.max(0, fort) * PAS + (dernier ? 0.5 : PAS - 0.02); // Le mot fort est dit, sa phrase est encore là.
  const fixe = () => tour(async () => { if (a.mort || a.joue || !a.ass) return; await poser(a, calme); await image(); await image(); if (!a.mort) copier(a); });
  restent++; // Tous les aperçus d'abord, les animations ensuite.
  a.pret = moteur({ demande: 'captions', style: style.id, text: phrase, strong: fort < 0 ? [] : [fort], scene: fond }).then(r => tour(async () => {
    if (a.mort) return; a.polices = r.fonts; a.ass = r.ass; a.duree = fin(r.ass) - 0.02;
  })).then(fixe, e => { if (!a.mort) scene.textContent = String(e); }).finally(() => restent--);
  return {
    pret: a.pret, stop() { a.joue = false; }, repos() { a.joue = false; fixe(); }, isActive: () => a.joue, kill() { a.mort = true; a.joue = false; },
    restart() {
      if (a.joue || !a.ass || restent) return; a.joue = true;
      tour(async () => { const t0 = performance.now(); let t = 0; while (a.joue && t < a.duree) { await poser(a, t); await image(); copier(a); t = (performance.now() - t0) / 1000; } a.joue = false; }).then(fixe);
    }
  };
};
/* Loin de la page, le moteur de dessin est fermé. Les cartes gardent leur dernière image, et il revient à la demande. */
let depart;
window.libererApercus = () => { clearTimeout(depart); depart = setTimeout(() => tour(async () => { if (etat.vue === 'soustitres' || !dessin) return; await dessin.destroy(); cadre.remove(); dessin = piste = null; chargees = new Set(); alleger(); }), 600); };
const NOMS = { cinema: 'Cinéma', cotes: 'Côtés' };
let liste;
window.stylesDeShorty = () => (liste ??= moteur({ demande: 'styles' }).then(l => l.map(s => ({ id: s.name, nom: NOMS[s.name] || s.name[0].toUpperCase() + s.name.slice(1), quoi: s.description })), e => { liste = null; throw e; }));
