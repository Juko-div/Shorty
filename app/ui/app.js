/* L'interface de Shorty. La conversation est dans fil.js, le lien avec Claude et ChatGPT dans ia.js. */
gsap.registerPlugin(ScrollTrigger, Flip);
const $ = s => document.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const el = (tag, cls, html) => { const e = document.createElement(tag); if (cls) e.className = cls; if (html != null) e.innerHTML = html; return e; };
const net = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
/* Les animations de Windows sont coupées sur ce PC : l'app a son propre réglage, actif par défaut. */
let garde = {}; try { garde = JSON.parse(localStorage.shorty || '{}'); } catch {}
const garder = v => { Object.assign(garde, v); try { localStorage.shorty = JSON.stringify(garde); } catch {} };
const calme = garde.calme === true; document.documentElement.toggleAttribute('data-calme', calme);
const temps = s => `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, '0')}`;
const CROIX = '<svg viewBox="0 0 16 16"><path d="M3 3l10 10M13 3L3 13"/></svg>', PLUS = '<svg viewBox="0 0 16 16"><path d="M8 2v12M2 8h12"/></svg>';
const LIRE = '<svg viewBox="0 0 16 16"><path d="M5 3l8 5-8 5z"/></svg>', PAUSE = '<svg viewBox="0 0 16 16"><path d="M4 3h3v10H4zM9 3h3v10H9z"/></svg>';
const clip = id => CLIPS.find(c => c.id === id) || SOURCES.find(s => s.id === id);
const forme = c => c.source && c.taille ? c.taille[0] / c.taille[1] : 9 / 16; // Largeur sur hauteur.
const etat = { vue: 'accueil', fil: null, clip: null, phrase: 'Personne ne savait qu’il allait tout perdre', fort: 6, fond: 'homme' };
const attente = (f, ms) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => f(...a), ms); }; };

/* ---------- Annonce ---------- */
/* Avec `retour`, elle propose d'annuler. `adieu` se fait quand ce n'est plus possible : elle est partie, ou une autre l'a remplacée. */
let bulle, dernier;
function annonce(t, retour, adieu) {
  const h = $('#annonce'), partir = () => { const f = dernier; dernier = null; f?.(); }; bulle?.kill(); partir(); dernier = adieu; h.textContent = t;
  if (retour) { const b = el('button', '', 'Annuler'); b.onclick = () => { dernier = null; bulle.kill(); bulle = gsap.to(h, { y: -110, duration: .25, ease: 'power2.in', onComplete: () => b.remove() }); retour(); }; h.append(b); }
  bulle = gsap.timeline().to(h, { y: 0, duration: .3, ease: 'power3.out' }).to(h, { y: -110, duration: .25, ease: 'power2.in' }, retour ? 7 : 2).call(() => { h.textContent = ''; partir(); });
}

/* ---------- La boîte : une seule, qui suit la vue ---------- */
const boite = $('#boite'), saisie = $('#saisie'), BARRE = 40;
const hauteur = () => $('#main').clientHeight, depart = () => $('#heros').offsetHeight, galerie = () => depart() - 18; // La page commence sous la barre de titre.
const occupee = () => boite.contains(document.activeElement) || saisie.value || jetons.length;
function cible() {
  const m = $('#main').getBoundingClientRect(), H = innerHeight;
  if (etat.clip) { const r = placeVis(); return { x: r.ix, y: H - 20, w: r.iw, dock: true }; }
  const p = etat.vue === 'accueil' ? Math.min(1, $('#v-accueil').scrollTop / (depart() * .72)) : 1;
  const serre = etat.vue !== 'fil' && !(p < 1 ? saisie.value || jetons.length : occupee()), dw = Math.min(serre ? 330 : 660, m.width - 48), dock = { x: m.left + (m.width - dw) / 2, y: H - 16, w: dw, dock: true, serre };
  if (etat.vue !== 'accueil') return dock;
  const hw = Math.min(680, m.width - 48);
  const haut = m.top + m.height * .13 + $('#heros h1').offsetHeight + 26 + boite.offsetHeight * (1 - p);
  return { x: gsap.utils.interpolate(m.left + (m.width - hw) / 2, dock.x, p), y: gsap.utils.interpolate(haut, dock.y, p), w: gsap.utils.interpolate(hw, dw, p), dock: p > .35, serre: p > .35 && serre };
}
function sujet() { // Les clips joints d'abord : une source jointe avec eux sert à les changer.
  const l = vises(), n = l.filter(j => !j.source).length; return n ? `Que changer sur ${n > 1 ? 'ces clips' : 'ce clip'} ?` : l.length ? `Que faire de ${l.length > 1 ? 'ces vidéos' : 'cette vidéo'} ?` : '';
}
const invite = c => sujet() || (c.serre ? 'Demander à Shorty' : etat.vue === 'fil' ? 'Répondre' : 'Dépose une vidéo, colle un lien ou décris le montage');
function placer(anime) { // y est le bas de la boîte : elle grandit vers le haut.
  let c = cible(); if (boite.classList.contains('dock') !== !!c.dock) { boite.classList.toggle('dock', c.dock); c = cible(); }
  boite.classList.toggle('serre', !!c.serre); boite.classList.toggle('petit', !!etat.clip && c.w < 360); suite(); saisie.placeholder = invite(c);
  const v = { x: c.x, y: c.y, width: c.w, yPercent: -100 };
  if (anime && !calme) gsap.to(boite, { ...v, duration: .55, ease: 'power3.inOut', overwrite: true }); else gsap.set(boite, { ...v, overwrite: true });
}
const ajuster = () => { saisie.style.height = 'auto'; saisie.style.height = Math.min(160, saisie.scrollHeight) + 'px'; saisie.style.overflowY = saisie.scrollHeight > 160 ? 'auto' : 'hidden'; };
saisie.addEventListener('input', () => { ajuster(); bouton(); });
boite.addEventListener('focusin', e => { if (!boite.contains(e.relatedTarget)) placer(true); });
boite.addEventListener('focusout', e => { if (!boite.contains(e.relatedTarget)) setTimeout(() => placer(true)); });
boite.addEventListener('pointerdown', e => { if (e.target === boite || e.target.closest('.jetons,.ia') === e.target) { e.preventDefault(); saisie.focus(); } });
saisie.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); boite.requestSubmit(); } });
const jetons = [];
/* Ce que la demande concerne : les clips et les sources joints, sinon la vidéo ouverte. */
const jeton = (c, i = 0) => { const v = c.versions[i]; return { nom: (c.versions.length > 1 ? `${v.numero > 1 ? `Version ${v.numero}` : 'Original'} : ` : '') + v.titre, cle: v.chemin, video: v.chemin, source: !!c.source, montage: v.montage, img: v.vignette }; };
const vises = () => { const l = jetons.filter(j => j.video); return l.length || !etat.clip ? l : [jeton(etat.clip, version)]; };
/* Hors d'une conversation, la boîte dit laquelle recevra le message. */
function suite() { const f = etat.vue !== 'fil' && filDe(etat.fil), o = $('#ou'); o.hidden = !f; if (f) o.firstChild.textContent = `Dans « ${f.nom} »`; }
function joindre(j, depuis) {
  j.cle ||= j.chemin || j.nom; if (jetons.some(x => x.cle === j.cle)) return annonce('Déjà dans la boîte');
  jetons.push(j);
  const e = el('span', 'jeton', `${j.img ? `<img src="${j.img}" alt="">` : `<span class="pic" style="${j.css || ''}">${j.pic || ''}</span>`}<span>${net(j.nom)}</span><button type="button" aria-label="Retirer ${net(j.nom)}">${CROIX}</button>`);
  e.querySelector('button').onclick = () => { jetons.splice(jetons.indexOf(j), 1); e.remove(); bouton(); placer(); };
  $('#jetons').append(e); bouton(); placer();
  if (depuis && !calme) {
    const a = depuis.getBoundingClientRect(), b = e.getBoundingClientRect(), v = j.img ? Object.assign(new Image(), { src: j.img }) : el('span'); v.className = 'vole'; document.body.append(v);
    gsap.set(e, { opacity: 0 });
    gsap.fromTo(v, { left: a.left, top: a.top, width: a.width, height: a.height }, { left: b.left + 4, top: b.top + 4, width: 24, height: 30, borderRadius: 6, duration: .55, ease: 'power3.inOut', onComplete() { v.remove(); gsap.set(e, { opacity: 1 }); } });
  }
}
/* Un fichier joint reste où il est : seul son chemin part avec le message. */
const fichier = f => joindre({ nom: f.split(/[\\/]/).pop(), pic: '▸', chemin: f });
$('#joindre').onclick = async () => { const f = await window.__TAURI__.core.invoke('plugin:dialog|open', { options: { multiple: true, title: 'Joindre une vidéo ou un brief', filters: [{ name: 'Vidéos et documents', extensions: ['mp4', 'mov', 'mkv', 'webm', 'avi', 'm4v', 'mp3', 'wav', 'png', 'jpg', 'jpeg', 'webp', 'pdf', 'txt', 'md', 'docx'] }] } }).catch(e => annonce(String(e))); [f].flat().filter(Boolean).forEach(fichier); saisie.focus(); };
for (const [nom, geste] of [['drag-enter', () => boite.classList.add('survol')], ['drag-leave', () => boite.classList.remove('survol')], ['drag-drop', e => { boite.classList.remove('survol'); e.payload.paths.forEach(fichier); saisie.focus(); }]]) window.__TAURI__.event.listen('tauri://' + nom, geste);

/* ---------- Cartes de clips : une image légère, la vidéo se charge seulement quand on ouvre le clip ---------- */
function carte(c, nue) { // Nue, elle ne montre que l'image : son titre reste dit aux lecteurs d'écran.
  const p = el('div', 'pose', `<button class="utiliser" aria-label="Ajouter ${net(c.titre)} au chat">Ajouter</button>`), b = el('button', 'carte', `<span class="media">${c.vignette ? `<img src="${c.vignette}" alt="" loading="lazy" decoding="async" draggable="false">` : '<span class="attend">Pas encore lisible</span>'}<span class="lire">${LIRE}</span></span>${nue ? '' : `<span class="nom"><span>${net(c.titre)}</span><i>${c.duree ? temps(c.duree) : ''}</i></span>`}`);
  if (nue) b.setAttribute('aria-label', `${c.titre}, ${c.campagne}`);
  b.dataset.id = c.id; p.dataset.flipId = c.id; p.prepend(b); p.lastChild.onclick = () => util(jeton(clip(c.id) || c), b.firstChild);
  b.onclick = () => ouvrir(clip(c.id), b.firstChild, $$('.carte', b.closest('.colonnes,.resultats,#sources')).map(x => x.dataset.id));
  return p;
}
const nbCol = () => Math.max(2, Math.min(6, Math.floor(($('#main').clientWidth - 54) / 185)));
function colonnes(hote, enfants, n) {
  hote.replaceChildren(...Array.from({ length: n }, () => { const c = el('div', 'col'), i = el('div', 'col-in'); c.append(i); return c; }));
  const ins = $$('.col-in', hote); enfants.forEach((e, i) => ins[i % n].append(e)); return ins;
}
const VITESSE = [0, 150, 50, 190, 90];

/* ---------- Accueil : l'éventail devient la galerie ---------- */
const TOUT = 'Tous les clips';
let filtre = TOUT; const cartes = new Map();
const dansFiltre = (c, f = filtre) => f === TOUT ? !c.essai : c.campagne === f;
const visible = e => { const r = e.getBoundingClientRect(); return r.bottom > -200 && r.top < innerHeight + 200; };
function mur(premiere) {
  const flip = premiere || calme ? null : Flip.getState($$('#mur .pose').filter(visible));
  const n = nbCol(), vues = CLIPS.filter(c => dansFiltre(c)).map(c => { // Une carte n'est refaite que si son clip a changé.
    const signe = JSON.stringify(c), connue = cartes.get(c.id); if (connue?.signe === signe) return connue.carte;
    const neuve = carte(c, true); cartes.set(c.id, { signe, carte: neuve }); return neuve;
  });
  $('#vide').hidden = vues.length > 0; $('#vide').textContent = 'Aucun clip ici pour le moment. Le prochain rendu de Shorty apparaîtra tout seul.';
  const ins = colonnes($('#mur'), vues, n), scroller = $('#v-accueil');
  ScrollTrigger.getAll().filter(t => t.vars.id === 'mur').forEach(t => t.kill());
  if (!calme) {
    const milieu = (n - 1) / 2, dispo = scroller.scrollHeight;
    ins.forEach((c, i) => {
      const d = i - milieu;
      gsap.fromTo(c.parentNode, { y: d * d * 24, x: -d * 26, rotation: d * 4.5, scale: .9, transformOrigin: '50% 0%' }, { y: 0, x: 0, rotation: 0, scale: 1, ease: 'power1.inOut', scrollTrigger: { id: 'mur', scroller, start: 0, end: () => depart() * .86, scrub: true } });
      if (vues.length > n * 2) gsap.fromTo(c, { y: 0 }, { y: -VITESSE[i % 5], ease: 'none', scrollTrigger: { id: 'mur', scroller, start: () => depart() * .86, end: 'max', scrub: true } });
    });
  }
  if (flip) Flip.from(flip, { duration: .6, ease: 'power3.inOut', absolute: true, onEnter: e => gsap.fromTo(e, { opacity: 0, scale: .9 }, { opacity: 1, scale: 1, duration: .4 }), onComplete: () => ScrollTrigger.refresh() });
}
/* Les campagnes du menu, la plus récente en premier, avec l'image de leur dernier clip. */
function campagnes() {
  const noms = [TOUT, ...new Set(CLIPS.filter(c => !c.essai).map(c => c.campagne)), ...new Set(CLIPS.filter(c => c.essai).map(c => c.campagne))];
  if (!noms.includes(filtre)) filtre = TOUT;
  $('#campagnes').replaceChildren(...noms.map(n => {
    const l = CLIPS.filter(c => dansFiltre(c, n)), i = l.find(c => c.vignette);
    const b = el('button', '', `${n === TOUT ? `<span class="pile">${l.filter(c => c.vignette).slice(0, 3).map(c => `<img src="${c.vignette}" alt="">`).join('')}</span>` : `<span class="mini">${i ? `<img src="${i.vignette}" alt="">` : ''}</span>`}<span>${net(n)}</span><i>${l.length}</i>`);
    b.dataset.campagne = n; b.title = n; b.onclick = () => { if (filtre !== n) { filtre = n; mur(); } aller('sorties'); }; return b;
  }));
  curseur.b = null; tenir();
}
/* La galerie suit le dossier : un clip rendu, corrigé ou retiré se voit sans rien faire. */
let essais = 0, relire;
async function synchroniser(discret) {
  clearTimeout(relire); let l; try { l = await lireSorties(); } catch (e) { return annonce(String(e)); }
  const avant = new Map(CLIPS.map(c => [c.id, c.versions.length])), change = JSON.stringify(l) !== JSON.stringify(CLIPS);
  const neufs = l.filter(c => !(avant.get(c.id) >= c.versions.length)); CLIPS = l;
  if (change) {
    if (etat.clip) { etat.clip = clip(etat.clip.id) || etat.clip; versions(); } campagnes(); mur(); curseur();
    if (!calme) neufs.forEach(c => { const m = $(`#mur .carte[data-id="${c.id}"] .media`); if (m) m.classList.add('neuve'); });
    if (neufs.length && discret !== true) { annonce(neufs.length > 1 ? `${neufs.length} nouveaux clips` : avant.has(neufs[0].id) ? `Nouvelle version : ${neufs[0].titre}` : `Nouveau clip : ${neufs[0].titre}`); if (!calme) gsap.fromTo($$('#campagnes button').filter(b => neufs.some(c => dansFiltre(c, b.dataset.campagne))).map(b => b.lastChild), { scale: 1.7, color: 'var(--tete)' }, { scale: 1, color: 'var(--doux)', duration: .8, ease: 'back.out(2)', clearProps: 'all' }); }
  }
  if (change) resultatsArrives();
  /* Les petites images se préparent à côté : on repasse les prendre, puis on attend le prochain changement. */
  if (l.some(c => c.versions.some(v => !v.vignette)) && essais++ < 20) relire = setTimeout(synchroniser, 1500); else essais = 0;
}
window.__TAURI__.event.listen('sorties', () => { essais = 0; synchroniser(); });
$('#v-accueil').addEventListener('scroll', () => {
  const p = Math.min(1, $('#v-accueil').scrollTop / (depart() * .72));
  if (p > .5 && document.activeElement === saisie && !saisie.value && !jetons.length) saisie.blur();
  if (etat.vue === 'accueil' && !etat.clip) placer(gsap.isTweening(boite) && !gsap.isTweening('#v-accueil'));
  gsap.set('#heros h1', { opacity: 1 - p * 1.8, y: -p * 40 }); curseur();
}, { passive: true });
if (!calme) addEventListener('mousemove', e => { // Profondeur à la souris, seulement sur l'éventail.
  if (etat.vue !== 'accueil' || etat.clip || $('#v-accueil').scrollTop > depart() * .7) return;
  const k = e.clientX / innerWidth - .5; $$('#mur .col-in').forEach((c, i, t) => gsap.to(c, { x: -k * (10 + Math.abs(i - (t.length - 1) / 2) * 16), duration: .9, ease: 'power2.out', overwrite: 'auto' }));
}, { passive: true });

/* ---------- Lecture ---------- */
let liste = [], origine;
function placeVis() {
  const W = innerWidth, H = innerHeight - BARRE, f = etat.clip ? forme(etat.clip) : 0;
  if (f > .8) { // Une vidéo large prend la place, ses informations se serrent à côté.
    const ecart = W < 1000 ? 28 : 48, iw = Math.max(250, Math.min(340, W * .26)), w = Math.min(W - iw - ecart - 130, (H - 74) * f), h = w / f, x = (W - w - iw - ecart) / 2, y = (H - h - 30) / 2;
    return { x, y, w, h, ix: x + w + ecart, iy: Math.min(y, Math.max(20, (H - 400) / 2)), iw };
  }
  const h = Math.min(H - 74, W * .5 * 16 / 9), w = h * 9 / 16, ecart = W < 1000 ? 40 : 72, iw = Math.min(400, W - w - ecart - 130), gauche = (W - w - iw - ecart) / 2;
  return { x: gauche, y: (H - h - 30) / 2, iy: (H - h - 30) / 2, w, h, ix: gauche + w + ecart, iw };
}
let version = 0;
function versions() {
  const l = etat.clip.versions, h = $('#vversions'); h.hidden = l.length < 2;
  h.replaceChildren(...l.map((v, i) => { const b = el('button', '', v.numero > 1 ? `Version ${v.numero}` : 'Original'); b.setAttribute('aria-pressed', i === version); b.onclick = () => montrer(i); return b; }));
}
function montrer(i) {
  version = i; const v = etat.clip.versions[i] || etat.clip, film = $('#vvid'), f = v.teinte.map(x => Math.round(x * .3 + 14)); versions();
  $('#vimg').hidden = !v.vignette; if (v.vignette) $('#vimg').src = v.vignette; film.style.opacity = 0; film.onerror = () => { if (film.src) annonce('Cette vidéo ne se lit pas ici, Shorty peut quand même la monter'); }; film.src = v.video; film.onloadeddata = () => gsap.to(film, { opacity: 1, duration: .2 });
  gsap.to('#vfond', { backgroundColor: `rgb(${f})`, duration: .4 }); $('.barre').style.backgroundColor = `rgb(${f})`; $('.barre').classList.add('nuit');
  $('#vtitre').textContent = v.titre; $('#vleg').textContent = v.legende; $('#vcamp').textContent = etat.clip.campagne; $('#vdur').textContent = duree(v);
  const s = etat.clip.source; $('#vis').classList.toggle('source', !!s); $('#vdou').textContent = s ? 'Dossier' : 'Campagne'; $('#vquand').textContent = s ? 'Ajoutée le' : 'Rendu le';
  $('#vtype').textContent = s ? 'Image' : 'Retouche'; $('#vsorte').textContent = s ? `${v.taille ? v.taille.join(' × ') : 'Inconnue'}, ${poids(v.octets)}` : v.montage ? 'Rapide, montage gardé' : 'Montage absent, à refaire';
  $('#vdate').textContent = new Date(v.date * 1000).toLocaleString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric', hour: '2-digit', minute: '2-digit' }); $('#vfich').textContent = v.chemin; $('#vcopie').hidden = !v.legende;
  film.play().catch(() => {});
}
const duree = v => !v.duree ? 'Inconnue' : v.duree < 60 ? v.duree.toFixed(1).replace('.', ',') + ' s' : temps(v.duree);
function remplir(c) { etat.clip = c; montrer(0); poser(); placer(); }
/* Une vidéo fermée est vraiment retirée, sinon le moteur web garde ses images en mémoire. */
const alleger = attente(() => { if (!etat.clip) window.__TAURI__.core.invoke('alleger'); }, 1200);
function rendre() { const v = $('#vvid'); v.pause(); v.removeAttribute('src'); v.load(); alleger(); }
function poser() {
  const r = placeVis(); gsap.set('#vmedia', { left: r.x, top: r.y, width: r.w, height: r.h }); gsap.set('#vpiste', { left: r.x, top: r.y + r.h + 12, width: r.w }); gsap.set('#vinfos', { left: r.ix, top: r.iy, width: r.iw, maxHeight: innerHeight - BARRE - r.iy - 92 }); return r;
}
function ouvrir(c, media, ids) {
  arreter(); liste = ids; origine = media; $('#vis').hidden = false; const a = media.getBoundingClientRect(); etat.clip = c; const r = poser(); remplir(c); placer(true);
  gsap.fromTo('#vfond', { opacity: 0 }, { opacity: 1, duration: .35 });
  if (!calme) { gsap.set(media, { opacity: 0 }); gsap.fromTo('#vmedia', { x: a.left - r.x, y: a.top - BARRE - r.y, scale: a.width / r.w }, { x: 0, y: 0, scale: 1, duration: .55, ease: 'power3.inOut', onComplete: () => gsap.set(media, { opacity: 1 }) }); gsap.fromTo('#vinfos,#vpiste,#vferme', { opacity: 0 }, { opacity: 1, duration: .3, delay: .4 }); }
  $('#vferme').focus({ preventScroll: true });
}
function jour() { $('.barre').style.backgroundColor = ''; $('.barre').classList.remove('nuit'); }
function fermer() {
  if (!etat.clip) return; const c = etat.clip, r = placeVis(); etat.clip = null; $('#vvid').pause(); jour(); placer(true);
  const m = $$(`.vue.active .carte[data-id="${c.id}"] .media`)[0] || origine, a = m.getBoundingClientRect(), fin = () => { $('#vis').hidden = true; if (!etat.clip) rendre(); gsap.set(m, { opacity: 1 }); gsap.set('#vmedia', { clearProps: 'transform' }); m.parentNode.focus({ preventScroll: true }); };
  if (calme) return fin();
  gsap.set(m, { opacity: 0 }); gsap.set('#vinfos,#vpiste,#vferme', { opacity: 0 }); gsap.to('#vfond', { opacity: 0, duration: .4 });
  gsap.to('#vmedia', { x: a.left - r.x, y: a.top - BARRE - r.y, scale: a.width / r.w, duration: .48, ease: 'power3.inOut', onComplete: fin });
}
const voisin = d => { if (!etat.clip) return; liste = liste.filter(clip); remplir(clip(liste[(liste.indexOf(etat.clip.id) + d + liste.length) % liste.length])); };
$('#vferme').onclick = $('#vfond').onclick = fermer; $('#vprec').onclick = () => voisin(-1); $('#vsuiv').onclick = () => voisin(1);
$('#vmedia').onclick = () => { const v = $('#vvid'); v.paused ? v.play() : v.pause(); };
$('#vdossier').onclick = () => window.__TAURI__.core.invoke('montrer', { fichier: etat.clip.versions[version].chemin }).catch(e => annonce(String(e)));
$('#vajout').onclick = () => joindre(jeton(etat.clip, version), $('#vmedia'));
$('#vcopie').onclick = () => navigator.clipboard.writeText(etat.clip.versions[version].legende).then(() => annonce('Légende copiée'), () => annonce('Copie refusée par le navigateur'));
$('#vpiste').addEventListener('pointerdown', e => { const v = $('#vvid'), p = $('#vpiste'), va = x => { const r = p.getBoundingClientRect(); if (v.duration) v.currentTime = Math.max(0, Math.min(1, (x - r.left) / r.width)) * v.duration; }; va(e.clientX); p.setPointerCapture(e.pointerId); p.onpointermove = m => va(m.clientX); p.onpointerup = () => p.onpointermove = null; });
addEventListener('keydown', e => {
  if (!etat.clip || /TEXTAREA|INPUT/.test(e.target.tagName)) { if (e.key === 'Escape') fermer(); return; }
  if (e.key === 'Escape') fermer(); if (e.key === 'ArrowRight') voisin(1); if (e.key === 'ArrowLeft') voisin(-1); if (e.key === ' ' && e.target.tagName !== 'BUTTON') { e.preventDefault(); $('#vmedia').click(); }
});

gsap.ticker.add(() => { const v = $('#vvid'); if (!etat.clip || !v.duration) return; $('#vpos').style.transform = `scaleX(${v.currentTime / v.duration})`; if (etat.clip.source) { const t = `${temps(v.currentTime)} sur ${temps(v.duration)}`; if ($('#vdur').textContent !== t) $('#vdur').textContent = t; } });
const construire = {}; // Une page de la bibliothèque se construit quand on l'ouvre : voir bibliotheque.js.

/* ---------- Textes d'aperçu partagés ---------- */
const phrase = attente(() => { construire.phrase?.(); $$('.police .ligne').forEach(l => l.textContent = etat.phrase || 'Écris une phrase'); }, 160);
['#texte', '#texte2'].forEach((s, i, t) => { $(s).value = etat.phrase; $(s).oninput = e => { etat.phrase = e.target.value; $(t[1 - i]).value = etat.phrase; phrase(); }; });

/* ---------- Navigation ---------- */
/* Le menu tient dans la fenêtre : on montre ce qui rentre, le reste s'ouvre d'un clic. */
const deplie = new Set();
function tenir() {
  const a = $('#campagnes'), b = $('#fils'), rangs = h => [...h.children].filter(x => !x.matches('.plus-de')), na = rangs(a).length, nb = rangs(b).length;
  const place = Math.floor((innerHeight - BARRE - 428) / 36), pb = Math.min(nb, Math.max(2, Math.round(place * .4))), pa = Math.max(2, place - pb);
  for (const [h, n, max] of [[a, na, pa], [b, nb, Math.max(pb, place - Math.min(na, pa))]]) {
    h.querySelector('.plus-de')?.remove(); const coupe = n > max && !deplie.has(h.id), vus = coupe ? Math.max(1, max - 1) : n; rangs(h).forEach((x, i) => { x.hidden = i >= vus; });
    if (coupe) { const p = el('button', 'plus-de', `<span>${n - vus} de plus</span>`); p.onclick = () => { deplie.add(h.id); tenir(); }; h.append(p); }
  }
  curseur(true);
}
const volet = () => { const r = document.documentElement; if (innerWidth < 900) return r.toggleAttribute('data-tiroir'); garder({ replie: r.toggleAttribute('data-replie') }); refaire(); };
document.documentElement.toggleAttribute('data-replie', !!garde.replie); $('#volet').onclick = volet; $('#voile').onclick = () => document.documentElement.removeAttribute('data-tiroir');
$$('#menu section').forEach(s => { // Un titre replie sa partie, et l'app s'en souvient.
  const b = s.querySelector('.plier'), r = s.querySelector('.rangs'), plie = garde.plie ||= {};
  const mettre = (ouvert, vite) => { b.setAttribute('aria-expanded', ouvert); r.inert = !ouvert; gsap.to(r, { height: ouvert ? 'auto' : 0, opacity: ouvert ? 1 : 0, duration: vite || calme ? 0 : .28, ease: 'power3.inOut', onUpdate: () => curseur(true), onComplete: () => curseur(true) }); };
  if (plie[s.dataset.nom]) mettre(false, true); b.onclick = () => { const o = b.getAttribute('aria-expanded') !== 'true'; plie[s.dataset.nom] = !o; garder({ plie }); mettre(o); };
});
function curseur(suivre) { // La pastille glisse vers la ligne ouverte. En haut de l'accueil, rien n'est ouvert.
  const bas = etat.vue === 'accueil' && $('#v-accueil').scrollTop > depart() * .5;
  let b = etat.vue === 'fil' ? $$('#fils button').find(x => x.dataset.fil === etat.fil) : etat.vue === 'accueil' ? bas && $$('#campagnes button').find(x => x.dataset.campagne === filtre) : $(`#menu [data-vue="${etat.vue}"]`);
  $$('#menu .rangs button').forEach(x => x === b ? x.setAttribute('aria-current', 'page') : x.removeAttribute('aria-current'));
  if (b && (b.closest('.rangs').inert || b.closest('[hidden]'))) b = null;
  if (curseur.b === b && !suivre) return; const vient = !curseur.b; curseur.b = b;
  gsap.to('#curseur', b ? { x: b.offsetLeft, y: b.offsetTop, width: b.offsetWidth, height: b.offsetHeight, opacity: 1, duration: calme || suivre || vient ? 0 : .32, ease: 'power3.out', overwrite: true } : { opacity: 0, duration: .2, overwrite: true });
}
const faites = new Set();
function aller(v) {
  if (etat.clip) { $('#vis').hidden = true; etat.clip = null; rendre(); jour(); }
  document.documentElement.removeAttribute('data-tiroir'); if (v !== 'accueil' && document.activeElement === saisie && !saisie.value && v !== 'fil') saisie.blur();
  if (etat.vue === 'soustitres' && v !== 'soustitres') libererApercus();
  const but = v === 'sorties' ? galerie() : 0, vue = v === 'sorties' ? 'accueil' : v, neuve = vue !== etat.vue; if (neuve) arreter();
  etat.vue = vue; $$('.vue').forEach(s => s.classList.toggle('active', s.id === 'v-' + vue));
  if (construire[vue] && !faites.has(vue)) { faites.add(vue); construire[vue](); ScrollTrigger.refresh(); } else if (neuve) construire.relire?.(vue);
  if (vue === 'accueil') gsap.to('#v-accueil', { scrollTop: but, duration: calme || neuve ? 0 : .8, ease: 'power3.inOut', overwrite: true });
  if (neuve && !calme) gsap.fromTo('#v-' + vue, { opacity: 0 }, { opacity: 1, duration: .25, clearProps: 'opacity' });
  curseur(); choixIa(); bouton(); placer(true); if (v === 'accueil') saisie.focus({ preventScroll: true });
}
$$('#menu [data-vue]').forEach(b => b.onclick = () => aller(b.dataset.vue));
$('#neuf').onclick = () => { etat.fil = null; aller('accueil'); };
$('#ou').onclick = () => { etat.fil = null; choixIa(); bouton(); placer(); saisie.focus(); }; // Le message partira dans un nouveau montage.
addEventListener('keydown', e => { if (!e.ctrlKey) return; const t = e.key.toLowerCase(); if (t === 'n') { e.preventDefault(); $('#neuf').click(); } if (t === 'b') { e.preventDefault(); volet(); } });
const theme = t => { document.documentElement.dataset.theme = t; $('#theme span').textContent = t === 'sombre' ? 'Sombre' : 'Clair'; $('#theme').setAttribute('aria-label', t === 'sombre' ? 'Passer en clair' : 'Passer en sombre'); garder({ theme: t }); };
theme(garde.theme || 'clair');
$('#theme').onclick = () => { // Le nouveau fond s'étend depuis le bouton.
  const t = document.documentElement.dataset.theme === 'sombre' ? 'clair' : 'sombre'; if (calme || !document.startViewTransition) return theme(t);
  const r = $('#theme svg').getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
  document.startViewTransition(() => theme(t)).ready.then(() => document.documentElement.animate({ clipPath: [`circle(0 at ${x}px ${y}px)`, `circle(${Math.hypot(innerWidth, innerHeight)}px at ${x}px ${y}px)`] }, { duration: 520, easing: 'cubic-bezier(.6,0,.2,1)', pseudoElement: '::view-transition-new(root)' })).catch(() => {});
};
$('#anim').setAttribute('aria-pressed', !calme); $('#anim').title = calme ? 'Activer les animations' : 'Couper les animations'; $('#anim').onclick = () => { garder({ calme: !calme }); location.reload(); };
/* La boîte et le clip suivent la fenêtre pendant qu'on la tire, les colonnes se refont une fois arrêtée. */
function refaire() {
  const haut = $('#v-accueil').scrollTop > depart() * .5; mur(true); construire.ranger?.(); construire.tout?.(); tenir(); if (etat.clip) poser(); placer(); ScrollTrigger.refresh();
  if (haut && etat.vue === 'accueil' && $('#v-accueil').scrollTop < galerie()) $('#v-accueil').scrollTop = galerie();
}
const tard = attente(async () => { refaire(); garder({ plein: await ecran.isMaximized().catch(() => false) }); }, 160);
addEventListener('resize', () => { if (etat.clip) poser(); placer(); tard(); });

/* ---------- Ouverture : tout est à sa place avant de se montrer, puis l'éventail se déploie une fois ---------- */
async function deployer() {
  await Promise.race([document.fonts.load('500 20px Haas'), new Promise(ok => setTimeout(ok, 1500))]);
  $('#v-accueil').classList.add('active'); campagnes(); menuFils(); mur(true); curseur(); saisie.focus({ preventScroll: true }); placer();
  await Promise.race([Promise.all($$('#mur .col').map(c => c.querySelector('img')?.decode().catch(() => {}))), new Promise(ok => setTimeout(ok, 700))]);
  if (calme) $('#lever').remove(); else {
    gsap.to('#lever', { opacity: 0, duration: .3, ease: 'power1.out', onComplete: () => $('#lever').remove() });
    gsap.from('#mur', { y: hauteur() * .3, duration: .9, ease: 'power4.out', clearProps: 'transform' });
  }
  synchroniser(true).then(() => lireSources());
}
