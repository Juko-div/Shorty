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
function annonce(t) { $('#annonce').textContent = t; gsap.timeline({ overwrite: true }).to('#annonce', { y: 0, duration: .3, ease: 'power3.out' }).to('#annonce', { y: -110, duration: .25, ease: 'power2.in' }, 2); }

/* ---------- La boîte : une seule, qui suit la vue ---------- */
const boite = $('#boite'), saisie = $('#saisie'), BARRE = 40;
const hauteur = () => $('#main').clientHeight, depart = () => $('#heros').offsetHeight; // La page commence sous la barre de titre.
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
const combien = (n, mot) => `${n} ${mot}${n > 1 ? 's' : ''}`;
function carte(c, detail) {
  const p = el('div', 'pose', `<button class="utiliser" aria-label="Ajouter ${net(c.titre)} au chat">Ajouter</button>`), b = el('button', 'carte', `<span class="media">${c.vignette ? `<img src="${c.vignette}" alt="" loading="lazy" decoding="async" draggable="false">` : '<span class="attend">Pas encore lisible</span>'}<span class="lire">${LIRE}</span></span><span class="nom"><span>${net(c.titre)}</span><i>${c.duree ? temps(c.duree) : ''}</i></span>${detail ? `<span class="quoi">${net(c.campagne)}${c.versions.length > 1 ? `<br>${combien(c.versions.length, 'version')}` : ''}</span>` : ''}`);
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
  $('#entete-nom').textContent = filtre; $('#entete-nb').textContent = combien(vues.length, 'clip');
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
  gsap.set('#heros h1', { opacity: 1 - p * 1.8, y: -p * 40 }); gsap.set('#entete', { opacity: Math.max(0, p * 3 - 2) }); curseur();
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

/* ---------- Bibliothèque ---------- */
const util = (j, d) => joindre(j, d);
const construire = {
  async soustitres() {
    const g = $('#styles'); let STYLES; g.replaceChildren(el('p', 'vide', 'Shorty prépare les aperçus…')); try { STYLES = await stylesDeShorty(); } catch (e) { faites.delete('soustitres'); g.textContent = String(e); return; }
    g.replaceChildren(); const cartesS = STYLES.map(s => {
      const c = el('article', 'style', `<div class="media"><img alt=""><div class="scene"></div><button class="utiliser">Utiliser</button></div><span class="nom" style="display:block;padding:10px 2px 0">${s.nom}</span><span class="quoi" style="color:var(--doux);font-size:13.5px;line-height:1.35;display:block;padding:2px">${s.quoi}</span>`);
      c.s = s; c.querySelector('.utiliser').onclick = () => util({ nom: `Sous-titres ${s.nom}`, ref: `style de sous-titres « ${s.nom} »`, pic: 'Aa', css: 'font-weight:500' }, c.firstChild);
      c.onmouseenter = () => { chef.main = c; chef.joue(c); }; c.onmouseleave = () => { chef.main = null; }; return c;
    }); g.append(...cartesS);
    const vues = new Set(), oeil = new IntersectionObserver(l => l.forEach(x => x.isIntersecting ? vues.add(x.target) : vues.delete(x.target)), { root: $('#v-soustitres'), threshold: .6 }); cartesS.forEach(c => oeil.observe(c));
    /* Un seul aperçu bouge à la fois : léger pour le PC, calme pour l'œil. */
    const chef = { main: null, ici: null, i: -1, joue(c) { if (chef.ici && chef.ici !== c) chef.ici.tl?.repos(); chef.ici = c; c.tl?.restart(); },
      suite() { if (etat.vue !== 'soustitres') return chef.ici?.tl?.stop(); if (etat.clip || document.hidden || calme) return; if (chef.ici?.tl?.isActive()) return; if (chef.main) return chef.joue(chef.main); const t = cartesS.filter(c => vues.has(c)); if (!t.length) return; chef.i = (t.indexOf(chef.ici) + 1) % t.length; chef.joue(t[chef.i]); } };
    setInterval(() => chef.suite(), 350);
    const tout = () => cartesS.forEach(c => { c.tl?.kill(); c.tl = composer(c.querySelector('.scene'), c.s, etat.phrase || 'Écris une phrase', etat.fort); });
    const forts = () => { const m = etat.phrase.trim().split(/\s+/); $('#forts').replaceChildren(...m.map((w, i) => { const b = el('button', '', net(w)); b.setAttribute('aria-pressed', i === etat.fort); b.onclick = () => { etat.fort = i; forts(); tout(); }; return b; })); };
    const fond = f => { etat.fond = f; cartesS.forEach(c => c.querySelector('img').src = `${MEDIA}img/fond_${f}.webp`); $$('#fonds button').forEach(b => b.setAttribute('aria-pressed', b.dataset.f === f)); };
    ['homme', 'femme', 'gars'].forEach((f, i) => { const b = el('button', '', `<img src="${MEDIA}img/fond_${f}.webp" alt="">`); b.dataset.f = f; b.setAttribute('aria-label', `Fond ${i + 1}`); b.onclick = () => fond(f); $('#fonds').append(b); });
    construire.phrase = () => { const m = etat.phrase.trim().split(/\s+/); etat.fort = m.reduce((a, w, i) => w.length >= m[a].length ? i : a, 0); forts(); tout(); };
    construire.tout = tout; fond('homme'); forts();
    tout();
    if (!calme) cartesS.forEach(c => gsap.fromTo(c.querySelector('img'), { yPercent: -5 }, { yPercent: 5, ease: 'none', scrollTrigger: { trigger: c, scroller: '#v-soustitres', start: 'top bottom', end: 'bottom top', scrub: true } }));
    ScrollTrigger.refresh();
  },
  polices() {
    const file = POLICES.map(([, s]) => s[0][1]); (function suite() { const f = file.shift(); if (f) document.fonts.load(`20px ${nomPolice(f)}`).finally(() => setTimeout(suite, 30)); })(); // Une police à la fois, avant qu'on y arrive.
    const h = $('#polices'), oeil = new IntersectionObserver(l => l.forEach(x => { if (x.isIntersecting) { x.target.choisir(0); oeil.unobserve(x.target); } }), { root: $('#v-polices'), rootMargin: '300px' });
    POLICES.forEach(([nom, st], k) => {
      const r = el('div', 'police', `<div class="info"><span>${nom}</span><span class="graisses">${st.map(([n]) => `<button>${n}</button>`).join('')}</span><button class="prendre">Utiliser</button></div><div class="ligne"></div>`), l = r.lastChild, b = $$('.graisses button', r); let i = 0;
      r.choisir = n => { i = n; l.style.fontFamily = `${nomPolice(st[n][1])},Haas`; b.forEach((x, q) => x.setAttribute('aria-pressed', q === n)); }; b.forEach((x, n) => x.onclick = () => r.choisir(n));
      l.textContent = etat.phrase; r.querySelector('.prendre').onclick = () => util({ nom: `${nom} ${st[i][0]}`, ref: `police ${nom} ${st[i][0]} (assets/fonts/${st[i][1]})`, pic: 'Aa', css: `font-family:${nomPolice(st[i][1])}` }, l); h.append(r); oeil.observe(r);
      if (!calme) gsap.fromTo(l, { x: k % 2 ? 110 : 0 }, { x: k % 2 ? 0 : 80, ease: 'none', scrollTrigger: { trigger: r, scroller: '#v-polices', start: 'top bottom', end: 'bottom top', scrub: .4 } });
    });
  },
  couleurs() {
    let i = 9, scene = 'bureau'; const apres = $('#apres'), pos = { p: 100 }, pose = () => { apres.style.clipPath = `inset(0 0 0 ${pos.p}%)`; $('#lame').style.left = pos.p + '%'; };
    const vers = gsap.quickTo(pos, 'p', { duration: calme ? 0 : .35, ease: 'power3', onUpdate: pose });
    const maj = () => { $('#avant').src = `${MEDIA}img/lut_${scene}_0.webp`; apres.src = `${MEDIA}img/lut_${scene}_${i}.webp`; $('#lutnom').textContent = LUTS[i - 1].replace('-STD', '').replace('orange_teal', 'Orange teal'); $$('#luts button').forEach((b, k) => { b.setAttribute('aria-pressed', k + 1 === i); b.querySelector('img').src = `${MEDIA}img/lut_${scene}_${k + 1}_p.webp`; }); $$('#scenes button').forEach(b => b.setAttribute('aria-pressed', b.dataset.f === scene)); };
    LUTS.forEach((n, k) => { const b = el('button', '', `<span class="vig"><img alt=""></span>${n.replace('-STD', '').replace('orange_teal', 'Orange teal')}`); b.onclick = () => { i = k + 1; maj(); }; $('#luts').append(b); });
    ['bureau', 'plateau', 'bateau'].forEach((s, k) => { const b = el('button', '', `<img src="${MEDIA}img/lut_${s}_0_p.webp" alt="">`); b.dataset.f = s; b.setAttribute('aria-label', `Image ${k + 1}`); b.onclick = () => { scene = s; maj(); }; $('#scenes').append(b); });
    $('#etalon').addEventListener('pointermove', e => { const r = $('#etalon').getBoundingClientRect(); vers((e.clientX - r.left) / r.width * 100); });
    $('#force').oninput = e => { apres.style.opacity = e.target.value / 100; $('#forceval').textContent = e.target.value; };
    $('#lututil').onclick = () => util({ nom: `${$('#lutnom').textContent} à ${$('#force').value} %`, ref: `couleur (LUT) ${LUTS[i - 1]}, intensité ${$('#force').value} %`, img: `${MEDIA}img/lut_${scene}_${i}_p.webp` }, $$('#luts button')[i - 1].firstChild);
    const glisse = () => { const b = $('#luts'), W = b.clientWidth; $$('img', b).forEach(m => { const r = m.parentNode.getBoundingClientRect(); m.style.transform = `translateX(${-19 * Math.max(0, Math.min(1, (r.left - b.getBoundingClientRect().left) / W))}%)`; }); }; $('#luts').addEventListener('scroll', glisse, { passive: true });
    $('#luts').addEventListener('wheel', e => { if (Math.abs(e.deltaY) > Math.abs(e.deltaX)) { $('#luts').scrollLeft += e.deltaY; e.preventDefault(); } }, { passive: false });
    maj(); glisse(); pose(); vers(50);
  },
  cadres() {
    const n = nbCol(), ins = colonnes($('#cadres'), CADRES.map(c => { const e = el('article', 'cadre', `<div class="media"><img src="${MEDIA}img/cadre_${c}.webp" alt="" loading="lazy"><button class="utiliser">Utiliser</button></div><span style="display:block;padding:9px 2px">${CADRE_NOMS[c] || c}</span>`); e.querySelector('button').onclick = () => util({ nom: `Cadre ${CADRE_NOMS[c]}`, ref: `format ${c} (${CADRE_NOMS[c]})`, img: `${MEDIA}img/cadre_${c}.webp` }, e.firstChild); return e; }), n);
    if (!calme) ins.forEach((c, i) => gsap.fromTo(c, { y: VITESSE[i % 5] * .7 }, { y: 0, ease: 'none', scrollTrigger: { scroller: '#v-cadres', trigger: '#cadres', start: 'top bottom', end: 'max', scrub: true } }));
  },
  sons() { // Un rayon par type de son, des cases toutes pareilles, rangées sur la même grille.
    const h = $('#sons'), t = $('#types'), nomme = n => { n = n.replace(/ 0+1$/, ''); return n[0].toUpperCase() + n.slice(1); };
    const rayons = RAYONS.map(([nom, g]) => [nom, SFX.filter(s => g.includes(s.groupe))]), ranges = RAYONS.flatMap(([, g]) => g); rayons.push(['Autres', SFX.filter(s => !ranges.includes(s.groupe))]);
    const pleins = rayons.filter(([, l]) => l.length); pleins.forEach(([nom, l]) => {
      const p = el('section', 'rayon', `<h2>${nom}</h2><div class="blocs"></div>`); p.dataset.type = nom; l.forEach(s => {
        const n = net(nomme(s.nom)), b = el('div', 'son', `<button class="onde" aria-label="Écouter ${n}">${onde(s.onde)}<i class="moment" title="L’instant qui tombe sur le mot" style="left:calc(9px + (100% - 18px) * ${s.moment / s.duree})"></i></button><div class="nom"><span>${n}</span><i>${s.duree.toFixed(s.duree < .1 ? 2 : 1).replace('.', ',')} s</i></div><button class="plus" aria-label="Utiliser ${n}">${PLUS}</button>`);
        b.firstChild.onclick = () => ecouter(s, b); b.querySelector('.plus').onclick = () => util({ nom: nomme(s.nom), pic: '♪', ref: `son « ${s.nom} »` }, b.firstChild); p.lastChild.append(b);
      }); h.append(p);
    });
    const choisir = nom => { arreter(); $$('button', t).forEach(b => b.setAttribute('aria-pressed', b.dataset.type === nom)); $$('.rayon', h).forEach(r => { r.hidden = nom !== 'Tous' && r.dataset.type !== nom; }); $('#v-sons').scrollTop = 0; };
    [['Tous', SFX], ...pleins].forEach(([nom, l]) => { const b = el('button', '', `${nom}<i>${l.length}</i>`); b.dataset.type = nom; b.onclick = () => { choisir(nom); if (!calme) gsap.fromTo($$('.rayon:not([hidden]) .son', h), { opacity: 0, y: 8 }, { opacity: 1, y: 0, duration: .25, stagger: .015, ease: 'power2.out', clearProps: 'all' }); }; t.append(b); }); choisir('Tous');
  },
  musique() {
    const h = $('#musiques'); MUSIQUES.forEach(s => {
      const nom = s.boucle ? s.nom.replace(/^\d+ /, '').replace(' - 45s', '') : s.nom, r = el('div', 'titre', `<button class="jouer" aria-label="Écouter ${net(nom)}">${LIRE}</button><b>${net(nom)}</b><div class="onde">${onde(s.onde, 1)}</div><i>${temps(s.duree)}</i><button class="util" aria-label="Utiliser ${net(nom)}">${PLUS}</button>`);
      r.firstChild.onclick = () => ecouter(s, r); r.querySelector('.onde').onpointerdown = e => { const o = e.currentTarget, va = x => { const b = o.getBoundingClientRect(); son.currentTime = Math.max(0, Math.min(.999, (x - b.left) / b.width)) * s.duree; }; if (hote !== r) ecouter(s, r); va(e.clientX); o.setPointerCapture(e.pointerId); o.onpointermove = m => va(m.clientX); o.onpointerup = () => o.onpointermove = null; }; r.querySelector('.util').onclick = () => util({ nom, ref: `musique « ${s.nom} »`, pic: '♪' }, r.querySelector('b')); r.cle = nom.toLowerCase(); h.append(r);
    });
    $('#cherche').oninput = e => { const q = e.target.value.trim().toLowerCase(); $$('.titre', h).forEach(r => r.style.display = r.cle.includes(q) ? '' : 'none'); };
  }
};
function onde(o, fin) { const n = o.length; return `<svg viewBox="0 0 ${n * 3} 100" preserveAspectRatio="none" aria-hidden="true"><path d="${o.map((v, i) => { const h = Math.max(3, v * .82); return `M${i * 3 + .6} ${50 - h / 2}h${fin ? 1.5 : 1.8}v${h}h-${fin ? 1.5 : 1.8}z`; }).join('')}"/></svg>`; }

/* ---------- Écoute : l'onde se remplit, et les barres se lèvent là où le son passe ---------- */
const son = new Audio(), toile = el('canvas', 'joueur'); let hote, piste, force;
function arreter() {
  son.pause(); if (!hote) return; const h = hote; hote = null; h.classList.remove('joue', 'frappe');
  const j = h.querySelector('.jouer'), t = h.querySelector(':scope > i'); if (j) j.innerHTML = LIRE; if (t) t.textContent = temps(piste.duree); toile.remove();
}
function ecouter(s, h) {
  if (hote === h) { const j = h.querySelector('.jouer'); if (son.paused) son.play(); else son.pause(); if (j) j.innerHTML = son.paused ? LIRE : PAUSE; return; }
  arreter(); hote = h; piste = s; force = new Float32Array(s.onde.length); son.src = s.src; h.classList.add('joue'); h.querySelector('.onde').append(toile);
  const j = h.querySelector('.jouer'); if (j) j.innerHTML = PAUSE; son.play().catch(e => { if (e.name === 'AbortError') return; arreter(); annonce('Fichier introuvable'); });
}
son.onended = arreter;
function dessiner() {
  const o = piste.onde, n = o.length, L = toile.clientWidth, H = toile.clientHeight, d = devicePixelRatio; if (!L) return;
  if (toile.width !== Math.round(L * d)) toile.width = Math.round(L * d); if (toile.height !== Math.round(H * d)) toile.height = Math.round(H * d);
  const x = toile.getContext('2d'), pas = L / n, large = Math.max(1.5, Math.min(4, pas * .56)), t = son.currentTime / (son.duration || piste.duree), ici = t * n, encre = getComputedStyle(toile).color;
  x.setTransform(d, 0, 0, d, 0, 0); x.clearRect(0, 0, L, H); x.fillStyle = encre;
  const portee = Math.max(1.6, 11 / pas); // La vague fait la même largeur sur un son court et sur une musique.
  for (let i = 0; i < n; i++) {
    const e = (i + .5 - ici) / portee, but = son.paused ? 0 : Math.exp(-e * e); force[i] += (but - force[i]) * (but > force[i] ? .5 : .12);
    const h = Math.min(H, Math.max(2.5, o[i] / 100 * H * (.62 + force[i] * .38) + force[i] * 5)), plein = Math.max(0, Math.min(1, ici - i));
    x.globalAlpha = .26 + .74 * plein; x.beginPath(); x.roundRect(i * pas + (pas - large) / 2, (H - h) / 2, large, h, large / 2); x.fill();
  }
  if (piste.moment != null) hote.classList.toggle('frappe', son.currentTime >= piste.moment && son.currentTime < piste.moment + .22);
  const c = hote.querySelector(':scope > i'), s = temps(son.currentTime); if (c && c.textContent !== s) c.textContent = s;
}
gsap.ticker.add(() => { if (hote) dessiner(); const v = $('#vvid'); if (!etat.clip || !v.duration) return; $('#vpos').style.transform = `scaleX(${v.currentTime / v.duration})`; if (etat.clip.source) { const t = `${temps(v.currentTime)} sur ${temps(v.duration)}`; if ($('#vdur').textContent !== t) $('#vdur').textContent = t; } });

/* ---------- Textes d'aperçu partagés ---------- */
const phrase = attente(() => { construire.phrase?.(); $$('.police .ligne').forEach(l => l.textContent = etat.phrase || 'Écris une phrase'); }, 160);
['#texte', '#texte2'].forEach((s, i, t) => { $(s).value = etat.phrase; $(s).oninput = e => { etat.phrase = e.target.value; $(t[1 - i]).value = etat.phrase; phrase(); }; });

/* ---------- Navigation ---------- */
/* Le menu tient dans la fenêtre : on montre ce qui rentre, le reste s'ouvre d'un clic. */
const deplie = new Set();
function tenir() {
  const a = $('#campagnes'), b = $('#fils'), rangs = h => $$('button:not(.plus-de)', h), na = rangs(a).length, nb = rangs(b).length;
  const place = Math.floor((innerHeight - BARRE - 412) / 32), pb = Math.min(nb, Math.max(2, Math.round(place * .4))), pa = Math.max(2, place - pb);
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
  if (b && (b.closest('.rangs').inert || b.hidden)) b = null;
  if (curseur.b === b && !suivre) return; const vient = !curseur.b; curseur.b = b;
  gsap.to('#curseur', b ? { x: b.offsetLeft, y: b.offsetTop, width: b.offsetWidth, height: b.offsetHeight, opacity: 1, duration: calme || suivre || vient ? 0 : .32, ease: 'power3.out', overwrite: true } : { opacity: 0, duration: .2, overwrite: true });
}
const faites = new Set();
function aller(v) {
  if (etat.clip) { $('#vis').hidden = true; etat.clip = null; rendre(); jour(); }
  document.documentElement.removeAttribute('data-tiroir'); if (v !== 'accueil' && document.activeElement === saisie && !saisie.value && v !== 'fil') saisie.blur();
  if (etat.vue === 'soustitres' && v !== 'soustitres') libererApercus();
  const but = v === 'sorties' ? depart() - 8 : 0, vue = v === 'sorties' ? 'accueil' : v, neuve = vue !== etat.vue; if (neuve) arreter();
  etat.vue = vue; $$('.vue').forEach(s => s.classList.toggle('active', s.id === 'v-' + vue));
  if (construire[vue] && !faites.has(vue)) { faites.add(vue); construire[vue](); ScrollTrigger.refresh(); }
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
  const haut = $('#v-accueil').scrollTop > depart() * .5; mur(true); if (faites.has('cadres')) construire.cadres(); construire.tout?.(); tenir(); if (etat.clip) poser(); placer(); ScrollTrigger.refresh();
  if (haut && etat.vue === 'accueil' && $('#v-accueil').scrollTop < depart() - 8) $('#v-accueil').scrollTop = depart() - 8;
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
