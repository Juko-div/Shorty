/* L'interface de Shorty. Étape 0 : les médias et les sous-titres sont vrais, les réponses du chat sont simulées. */
gsap.registerPlugin(ScrollTrigger, Flip);
const $ = s => document.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const el = (tag, cls, html) => { const e = document.createElement(tag); if (cls) e.className = cls; if (html != null) e.innerHTML = html; return e; };
const net = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
/* Les animations de Windows sont coupées sur ce PC : l'app a son propre réglage, actif par défaut. */
let garde = {}; try { garde = JSON.parse(localStorage.shorty || '{}'); } catch {}
const garder = v => { Object.assign(garde, v); try { localStorage.shorty = JSON.stringify(garde); } catch {} };
const calme = garde.calme === true;
const temps = s => `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, '0')}`;
const img = id => `${MEDIA}img/${id}.webp`, CROIX = '<svg viewBox="0 0 16 16"><path d="M3 3l10 10M13 3L3 13"/></svg>', PLUS = '<svg viewBox="0 0 16 16"><path d="M8 2v12M2 8h12"/></svg>';
const LIRE = '<svg viewBox="0 0 16 16"><path d="M5 3l8 5-8 5z"/></svg>', PAUSE = '<svg viewBox="0 0 16 16"><path d="M4 3h3v10H4zM9 3h3v10H9z"/></svg>';
const clip = id => CLIPS.find(c => c.id === id);
const etat = { vue: 'accueil', fil: null, clip: null, phrase: 'Personne ne savait qu’il allait tout perdre', fort: 6, fond: 'homme' };
const attente = (f, ms) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => f(...a), ms); }; };

/* ---------- Annonce ---------- */
function annonce(t) { $('#annonce').textContent = t; gsap.timeline({ overwrite: true }).to('#annonce', { y: 0, duration: .3, ease: 'power3.out' }).to('#annonce', { y: -60, duration: .25, ease: 'power2.in' }, 2); }

/* ---------- La boîte : une seule, qui suit la vue ---------- */
const boite = $('#boite'), saisie = $('#saisie');
function cible() {
  const m = $('#main').getBoundingClientRect(), H = innerHeight;
  if (etat.clip) { const r = placeVis(); return { x: r.ix, y: H - 28, w: r.iw, dock: true }; }
  const dw = Math.min(620, m.width - 48), dock = { x: m.left + (m.width - dw) / 2, y: H - 22, w: dw, dock: true };
  if (etat.vue !== 'accueil') return dock;
  const s = $('#v-accueil').scrollTop, p = Math.min(1, s / (H * .42)), hw = Math.min(680, m.width - 48);
  const haut = m.top + H * .15 + $('#heros h1').offsetHeight + 34 + 142;
  return { x: gsap.utils.interpolate(m.left + (m.width - hw) / 2, dock.x, p), y: gsap.utils.interpolate(haut, dock.y, p), w: gsap.utils.interpolate(hw, dw, p), dock: p > .35 };
}
function placer(anime) { // y est le bas de la boîte : elle grandit vers le haut.
  const c = cible(); boite.classList.toggle('dock', c.dock);
  const v = { x: c.x, y: c.y, width: c.w, yPercent: -100 };
  if (anime && !calme) gsap.to(boite, { ...v, duration: .55, ease: 'power3.inOut', overwrite: true }); else gsap.set(boite, { ...v, overwrite: true });
}
saisie.addEventListener('input', () => { saisie.style.height = 'auto'; saisie.style.height = Math.min(160, saisie.scrollHeight) + 'px'; });
saisie.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); boite.requestSubmit(); } });
const jetons = [];
function joindre(j, depuis) {
  if (jetons.some(x => x.nom === j.nom)) return annonce('Déjà dans la boîte');
  jetons.push(j);
  const e = el('span', 'jeton', `${j.img ? `<img src="${j.img}" alt="">` : `<span class="pic" style="${j.css || ''}">${j.pic || ''}</span>`}<span>${net(j.nom)}</span><button type="button" aria-label="Retirer ${net(j.nom)}">${CROIX}</button>`);
  e.querySelector('button').onclick = () => { jetons.splice(jetons.indexOf(j), 1); e.remove(); };
  $('#jetons').append(e);
  if (depuis && !calme) {
    const a = depuis.getBoundingClientRect(), b = e.getBoundingClientRect(), v = j.img ? Object.assign(new Image(), { src: j.img }) : el('span'); v.className = 'vole'; document.body.append(v);
    gsap.set(e, { opacity: 0 });
    gsap.fromTo(v, { left: a.left, top: a.top, width: a.width, height: a.height }, { left: b.left + 4, top: b.top + 4, width: 24, height: 30, borderRadius: 6, duration: .55, ease: 'power3.inOut', onComplete() { v.remove(); gsap.set(e, { opacity: 1 }); } });
  }
}
$('#joindre').onclick = () => $('#fichier').click();
const video = f => f && joindre({ nom: f.name, pic: '▸' });
$('#fichier').onchange = e => { video(e.target.files[0]); e.target.value = ''; };
addEventListener('dragover', e => { e.preventDefault(); boite.classList.add('survol'); });
addEventListener('dragleave', e => { if (!e.relatedTarget) boite.classList.remove('survol'); });
addEventListener('drop', e => { e.preventDefault(); boite.classList.remove('survol'); [...e.dataTransfer.files].forEach(video); });

/* ---------- Cartes de clips : une seule vidéo partagée pour les survols ---------- */
const survol = Object.assign(document.createElement('video'), { muted: true, loop: true, playsInline: true }); let minuteur;
function carte(c, detail) {
  const b = el('button', 'carte', `<span class="media"><img src="${img(c.id + '_p')}" alt="" decoding="async" draggable="false"></span><span class="nom"><span>${net(c.titre)}</span><i>${temps(c.duree)}</i></span>${detail ? `<span class="quoi">${net(c.campagne)}</span>` : ''}`);
  b.dataset.id = c.id; b.dataset.flipId = c.id;
  b.onmouseenter = () => { minuteur = setTimeout(() => { survol.src = `${MEDIA}clips/${c.id}.mp4`; survol.style.opacity = 0; b.firstChild.append(survol); survol.play().then(() => gsap.to(survol, { opacity: 1, duration: .2 })).catch(() => {}); }, 140); };
  b.onmouseleave = () => { clearTimeout(minuteur); survol.pause(); survol.remove(); };
  b.onclick = () => ouvrir(c, b.firstChild, $$('.carte', b.closest('.colonnes,.resultats')).map(x => x.dataset.id));
  return b;
}
const nbCol = () => innerWidth < 860 ? 2 : innerWidth < 1280 ? 4 : 5;
function colonnes(hote, enfants, n) {
  hote.replaceChildren(...Array.from({ length: n }, () => { const c = el('div', 'col'), i = el('div', 'col-in'); c.append(i); return c; }));
  const ins = $$('.col-in', hote); enfants.forEach((e, i) => ins[i % n].append(e)); return ins;
}
const VITESSE = [0, 150, 50, 190, 90];

/* ---------- Accueil : l'éventail devient la galerie ---------- */
let filtre = 'Tout', cartes;
const ordre = ['road1', 'caylus2', 'essai2', 'roadb4', 'essai4', 'mya3', 'essai1', 'caylus3', 'essai3', 'road2', 'poney1', 'caylus1', 'hey1', 'essai5', 'mya5', 'gm21', 'roadb2', 'poney3', 'essai6', 'hey2', 'mya2', 'gm31', 'poney2', 'hey3'];
function mur(premiere) {
  const flip = premiere || calme ? null : Flip.getState($$('#mur .carte'));
  cartes ??= ordre.map(id => carte(clip(id), true));
  const n = nbCol(), vues = cartes.filter(c => filtre === 'Tout' || clip(c.dataset.id).campagne === filtre), ins = colonnes($('#mur'), vues, n), scroller = $('#v-accueil');
  ScrollTrigger.getAll().filter(t => t.vars.id === 'mur').forEach(t => t.kill());
  if (!calme) {
    const milieu = (n - 1) / 2, dispo = scroller.scrollHeight;
    ins.forEach((c, i) => {
      const d = i - milieu;
      gsap.fromTo(c.parentNode, { y: d * d * 24, x: -d * 26, rotation: d * 4.5, scale: .9, transformOrigin: '50% 0%' }, { y: 0, x: 0, rotation: 0, scale: 1, ease: 'power1.inOut', scrollTrigger: { id: 'mur', scroller, start: 0, end: () => innerHeight * .5, scrub: true } });
      if (vues.length > n * 2) gsap.fromTo(c, { y: 0 }, { y: -VITESSE[i % 5], ease: 'none', scrollTrigger: { id: 'mur', scroller, start: () => innerHeight * .5, end: 'max', scrub: true } });
    });
  }
  if (flip) Flip.from(flip, { duration: .6, ease: 'power3.inOut', absolute: true, onEnter: e => gsap.fromTo(e, { opacity: 0, scale: .9 }, { opacity: 1, scale: 1, duration: .4 }), onComplete: () => ScrollTrigger.refresh() });
}
['Tout', ...new Set(CLIPS.map(c => c.campagne))].forEach(n => {
  const b = el('button', '', net(n)); b.setAttribute('aria-pressed', n === 'Tout');
  b.onclick = () => { filtre = n; $$('#filtres button').forEach(x => x.setAttribute('aria-pressed', x === b)); mur(); gsap.to('#v-accueil', { scrollTop: innerHeight * .58 - 8, duration: calme ? 0 : .5, ease: 'power3.inOut', overwrite: true }); }; $('#filtres').append(b);
});
$('#v-accueil').addEventListener('scroll', () => {
  const p = Math.min(1, $('#v-accueil').scrollTop / (innerHeight * .42));
  if (etat.vue === 'accueil' && !etat.clip) placer(gsap.isTweening(boite));
  gsap.set('#heros h1', { opacity: 1 - p * 1.8, y: -p * 40 }); gsap.set('#filtres', { opacity: Math.max(0, p * 3 - 2), pointerEvents: p > .8 ? 'auto' : 'none' }); curseur();
}, { passive: true });
if (!calme) addEventListener('mousemove', e => { // Profondeur à la souris, seulement sur l'éventail.
  if (etat.vue !== 'accueil' || etat.clip || $('#v-accueil').scrollTop > innerHeight * .4) return;
  const k = e.clientX / innerWidth - .5; $$('#mur .col-in').forEach((c, i, t) => gsap.to(c, { x: -k * (10 + Math.abs(i - (t.length - 1) / 2) * 16), duration: .9, ease: 'power2.out', overwrite: 'auto' }));
}, { passive: true });

/* ---------- Lecture ---------- */
let liste = [], origine;
function placeVis() {
  const W = innerWidth, H = innerHeight;
  if (W < 860) { const h = Math.min(H - 250, W * .8 * 16 / 9), w = h * 9 / 16; return { x: (W - w) / 2, y: 20, w, h, ix: 24, iw: W - 48, bas: h + 58 }; }
  const h = Math.min(H - 110, (W * .5) * 16 / 9), w = h * 9 / 16, iw = Math.min(400, W - w - 160), gauche = (W - w - iw - 72) / 2;
  return { x: gauche, y: (H - h - 30) / 2, w, h, ix: gauche + w + 72, iw };
}
function remplir(c) {
  etat.clip = c; const f = c.teinte.map(v => Math.round(v * .3 + 14));
  $('#vimg').src = img(c.id); $('#vvid').src = `${MEDIA}clips/${c.id}.mp4`; gsap.to('#vfond', { backgroundColor: `rgb(${f})`, duration: .4 });
  $('#vtitre').textContent = c.titre; $('#vleg').textContent = c.legende; $('#vcamp').textContent = c.campagne; $('#vdur').textContent = c.duree.toFixed(1).replace('.', ',') + ' s';
  $('#vdate').textContent = new Date(c.date + 'T12:00').toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' }); $('#vfich').textContent = c.chemin; $('#vcopie').hidden = !c.legende;
  $('#vvid').play().catch(() => {}); saisie.placeholder = 'Que changer sur ce clip ?';
}
function poser() {
  const r = placeVis(); gsap.set('#vmedia', { left: r.x, top: r.y, width: r.w, height: r.h }); gsap.set('#vpiste', { left: r.x, top: r.y + r.h + 12, width: r.w }); gsap.set('#vinfos', { left: r.ix, top: r.bas || r.y, width: r.iw }); return r;
}
function ouvrir(c, media, ids) {
  arreter(); clearTimeout(minuteur); survol.pause(); survol.remove(); liste = ids; origine = media; $('#vis').hidden = false; const a = media.getBoundingClientRect(), r = poser(); remplir(c); placer(true);
  gsap.fromTo('#vfond', { opacity: 0 }, { opacity: 1, duration: .35 });
  if (!calme) { gsap.set(media, { opacity: 0 }); gsap.fromTo('#vmedia', { x: a.left - r.x, y: a.top - r.y, scale: a.width / r.w }, { x: 0, y: 0, scale: 1, duration: .55, ease: 'power3.inOut', onComplete: () => gsap.set(media, { opacity: 1 }) }); gsap.fromTo('#vinfos,#vpiste,#vferme', { opacity: 0 }, { opacity: 1, duration: .3, delay: .4 }); }
  $('#vferme').focus({ preventScroll: true });
}
function fermer() {
  if (!etat.clip) return; const c = etat.clip; etat.clip = null; $('#vvid').pause(); saisie.placeholder = PLACE; placer(true);
  const m = $$(`.vue.active .carte[data-id="${c.id}"] .media`)[0] || origine, a = m.getBoundingClientRect(), r = placeVis(), fin = () => { $('#vis').hidden = true; gsap.set(m, { opacity: 1 }); gsap.set('#vmedia', { clearProps: 'transform' }); m.parentNode.focus({ preventScroll: true }); };
  if (calme) return fin();
  gsap.set(m, { opacity: 0 }); gsap.set('#vinfos,#vpiste,#vferme', { opacity: 0 }); gsap.to('#vfond', { opacity: 0, duration: .4 });
  gsap.to('#vmedia', { x: a.left - r.x, y: a.top - r.y, scale: a.width / r.w, duration: .48, ease: 'power3.inOut', onComplete: fin });
}
const PLACE = saisie.placeholder;
const voisin = d => { if (etat.clip) remplir(clip(liste[(liste.indexOf(etat.clip.id) + d + liste.length) % liste.length])); };
$('#vferme').onclick = $('#vfond').onclick = fermer; $('#vprec').onclick = () => voisin(-1); $('#vsuiv').onclick = () => voisin(1);
$('#vmedia').onclick = () => { const v = $('#vvid'); v.paused ? v.play() : v.pause(); };
$('#vcopie').onclick = () => navigator.clipboard.writeText(etat.clip.legende).then(() => annonce('Légende copiée'), () => annonce('Copie refusée par le navigateur'));
$('#vpiste').addEventListener('pointerdown', e => { const v = $('#vvid'), p = $('#vpiste'), va = x => { const r = p.getBoundingClientRect(); if (v.duration) v.currentTime = Math.max(0, Math.min(1, (x - r.left) / r.width)) * v.duration; }; va(e.clientX); p.setPointerCapture(e.pointerId); p.onpointermove = m => va(m.clientX); p.onpointerup = () => p.onpointermove = null; });
addEventListener('keydown', e => {
  if (!etat.clip || /TEXTAREA|INPUT/.test(e.target.tagName)) { if (e.key === 'Escape') fermer(); return; }
  if (e.key === 'Escape') fermer(); if (e.key === 'ArrowRight') voisin(1); if (e.key === 'ArrowLeft') voisin(-1); if (e.key === ' ' && e.target.tagName !== 'BUTTON') { e.preventDefault(); $('#vmedia').click(); }
});

/* ---------- Montage : la conversation ---------- */
const ETAPES = ['Lecture de la vidéo', 'Transcription', 'Choix de trois extraits', 'Rendu en 1080 × 1920'];
let course;
function message(texte, sources) { return el('div', 'moi', `${net(texte)}${sources ? `<span class="source">${net(sources)}</span>` : ''}`); }
function resultats(ids, joue) {
  const r = el('div', 'resultats rendu'); r.append(...ids.map(id => carte(clip(id))));
  if (joue && !calme) $$('.media', r).forEach((m, i) => { m.style.setProperty('--p', '0%'); m.style.setProperty('--o', 1); gsap.to(m, { '--p': '100%', duration: 1.5, delay: i * .5, ease: 'none', onComplete: () => m.style.setProperty('--o', 0) }); });
  return r;
}
function ouvrirFil(i) { course?.kill(); etat.fil = i; const f = FILS[i], h = $('#fil'); h.replaceChildren(message(f.demande, f.source), el('ul', 'etapes', ETAPES.map(e => `<li class="ok">${e}</li>`).join('')), resultats(f.clips), el('p', 'lui', net(f.fin))); aller('fil'); $('#v-fil').scrollTop = 0; }
boite.addEventListener('submit', e => {
  e.preventDefault(); const t = saisie.value.trim(); if (!t && !jetons.length) return saisie.focus();
  const c = etat.clip, joints = [c && c.titre, ...jetons.map(j => j.nom)].filter(Boolean).join(', '); if (c) { $('#vis').hidden = true; etat.clip = null; $('#vvid').pause(); saisie.placeholder = PLACE; }
  jetons.length = 0; $('#jetons').replaceChildren(); saisie.value = ''; saisie.style.height = 'auto';
  const h = $('#fil'); if (etat.vue !== 'fil') { h.replaceChildren(); etat.fil = null; } course?.kill();
  h.append(message(t || 'Fais-en des clips', joints)); aller('fil');
  const etapes = c ? ['Lecture du clip', 'Modification du montage', 'Nouveau rendu'] : ETAPES, ul = el('ul', 'etapes', etapes.map(x => `<li>${x}</li>`).join('')), li = $$('li', ul), bas = () => gsap.to('#v-fil', { scrollTop: 1e6, duration: .4 });
  h.append(ul); course = gsap.timeline({ delay: .5 });
  li.forEach((x, i) => { course.call(() => { x.className = 'ici'; if (i === li.length - 1) { h.append(resultats(c ? [c.id] : ['essai1', 'essai2', 'essai4'], true)); bas(); } }, null, i * .8).call(() => { x.className = 'ok'; }, null, i === li.length - 1 ? i * .8 + 2.6 : i * .8 + .75); });
  course.call(() => { h.append(el('p', 'lui', c ? 'Nouvelle version prête. L’ancienne reste dans Sorties.' : 'Trois clips prêts. Ouvre-en un pour demander une retouche.'), el('p', 'note', 'Maquette : l’IA n’est pas branchée, cette réponse est simulée avec des clips déjà rendus.')); bas(); }); bas();
});

/* ---------- Bibliothèque ---------- */
const util = (j, d) => joindre(j, d);
const construire = {
  async soustitres() {
    const g = $('#styles'); let STYLES; try { STYLES = await stylesDeShorty(); } catch (e) { faites.delete('soustitres'); g.textContent = String(e); return; }
    g.replaceChildren(); const cartesS = STYLES.map(s => {
      const c = el('article', 'style', `<div class="media"><img alt=""><div class="scene"></div><button class="utiliser">Utiliser</button></div><span class="nom" style="display:block;padding:10px 2px 0">${s.nom}</span><span class="quoi" style="color:var(--doux);font-size:13.5px;line-height:1.35;display:block;padding:2px">${s.quoi}</span>`);
      c.s = s; c.querySelector('.utiliser').onclick = () => util({ nom: `Sous-titres ${s.nom}`, pic: 'Aa', css: 'font-weight:500' }, c.firstChild);
      c.onmouseenter = () => { chef.main = c; chef.joue(c); }; c.onmouseleave = () => { chef.main = null; }; return c;
    }); g.append(...cartesS);
    const vues = new Set(), oeil = new IntersectionObserver(l => l.forEach(x => x.isIntersecting ? vues.add(x.target) : vues.delete(x.target)), { root: $('#v-soustitres'), threshold: .6 }); cartesS.forEach(c => oeil.observe(c));
    /* Un seul aperçu bouge à la fois : léger pour le PC, calme pour l'œil. */
    const chef = { main: null, ici: null, i: -1, joue(c) { if (chef.ici && chef.ici !== c) chef.ici.tl?.repos(); chef.ici = c; c.tl?.restart(); },
      suite() { if (etat.vue !== 'soustitres' || etat.clip || document.hidden || calme) return; if (chef.ici?.tl?.isActive()) return; if (chef.main) return chef.joue(chef.main); const t = cartesS.filter(c => vues.has(c)); if (!t.length) return; chef.i = (t.indexOf(chef.ici) + 1) % t.length; chef.joue(t[chef.i]); } };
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
      l.textContent = etat.phrase; r.querySelector('.prendre').onclick = () => util({ nom: `${nom} ${st[i][0]}`, pic: 'Aa', css: `font-family:${nomPolice(st[i][1])}` }, l); h.append(r); oeil.observe(r);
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
    $('#lututil').onclick = () => util({ nom: `${$('#lutnom').textContent} à ${$('#force').value} %`, img: `${MEDIA}img/lut_${scene}_${i}_p.webp` }, $$('#luts button')[i - 1].firstChild);
    const glisse = () => { const b = $('#luts'), W = b.clientWidth; $$('img', b).forEach(m => { const r = m.parentNode.getBoundingClientRect(); m.style.transform = `translateX(${-19 * Math.max(0, Math.min(1, (r.left - b.getBoundingClientRect().left) / W))}%)`; }); }; $('#luts').addEventListener('scroll', glisse, { passive: true });
    $('#luts').addEventListener('wheel', e => { if (Math.abs(e.deltaY) > Math.abs(e.deltaX)) { $('#luts').scrollLeft += e.deltaY; e.preventDefault(); } }, { passive: false });
    maj(); glisse(); pose(); vers(50);
  },
  cadres() {
    const n = nbCol(), ins = colonnes($('#cadres'), CADRES.map(c => { const e = el('article', 'cadre', `<div class="media"><img src="${MEDIA}img/cadre_${c}.webp" alt="" loading="lazy"><button class="utiliser">Utiliser</button></div><span style="display:block;padding:9px 2px">${CADRE_NOMS[c] || c}</span>`); e.querySelector('button').onclick = () => util({ nom: `Cadre ${CADRE_NOMS[c]}`, img: `${MEDIA}img/cadre_${c}.webp` }, e.firstChild); return e; }), n);
    if (!calme) ins.forEach((c, i) => gsap.fromTo(c, { y: VITESSE[i % 5] * .7 }, { y: 0, ease: 'none', scrollTrigger: { scroller: '#v-cadres', trigger: '#cadres', start: 'top bottom', end: 'max', scrub: true } }));
  },
  sons() {
    const gr = {}; SFX.forEach(s => (gr[s.groupe] ??= []).push(s));
    Object.entries(gr).sort((a, b) => b[1].length - a[1].length).forEach(([nom, l], k) => {
      const p = el('section', 'piste', `<h2>${nom}</h2><div class="blocs"></div>`); l.forEach(s => {
        const b = el('div', 'son', `<button class="onde" style="width:100%" aria-label="Écouter ${net(s.nom)}">${onde(s.onde)}<i class="moment" style="left:${s.moment / s.duree * 100}%"></i><i class="lecture"></i></button><small>${net(s.nom)}</small><button class="plus" aria-label="Utiliser ${net(s.nom)}">${PLUS}</button>`);
        b.style.width = Math.max(74, s.duree * 130) + 'px'; b.firstChild.onclick = () => ecouter(s, b); b.querySelector('.plus').onclick = () => util({ nom: s.nom, pic: '♪' }, b.firstChild); p.lastChild.append(b);
      }); $('#sons').append(p);
      if (!calme) gsap.fromTo(p.lastChild, { x: 40 + (k % 3) * 46 }, { x: 0, ease: 'none', scrollTrigger: { trigger: p, scroller: '#v-sons', start: 'top bottom', end: 'top 55%', scrub: .3 } });
    });
  },
  musique() {
    const h = $('#musiques'); MUSIQUES.forEach(s => {
      const nom = s.boucle ? s.nom.replace(/^\d+ /, '').replace(' - 45s', '') : s.nom, r = el('div', 'titre', `<button class="jouer" aria-label="Écouter ${net(nom)}">${LIRE}</button><b>${net(nom)}</b><div class="onde">${onde(s.onde, 1)}<i class="lecture"></i></div><i>${temps(s.duree)}</i><button class="util">Utiliser</button>`);
      r.firstChild.onclick = () => ecouter(s, r); r.querySelector('.onde').onclick = e => { const p = e.offsetX / e.currentTarget.clientWidth; if (son.src0 !== s.src) ecouter(s, r); son.currentTime = p * s.duree; }; r.querySelector('.util').onclick = () => util({ nom, pic: '♪' }, r.querySelector('b')); r.cle = nom.toLowerCase(); h.append(r);
    });
    $('#cherche').oninput = e => { const q = e.target.value.trim().toLowerCase(); $$('.titre', h).forEach(r => r.style.display = r.cle.includes(q) ? '' : 'none'); };
  }
};
function onde(o, fin) { const n = o.length; return `<svg viewBox="0 0 ${n * 3} 100" preserveAspectRatio="none" aria-hidden="true"><path d="${o.map((v, i) => { const h = Math.max(3, v * .82); return `M${i * 3 + .6} ${50 - h / 2}h${fin ? 1.5 : 1.8}v${h}h-${fin ? 1.5 : 1.8}z`; }).join('')}"/></svg>`; }

/* ---------- Écoute ---------- */
const son = new Audio(); let hote;
function arreter() { son.pause(); if (hote) { hote.classList.remove('joue'); const j = hote.querySelector('.jouer'); if (j) j.innerHTML = LIRE; hote.querySelector('.lecture').style.width = 0; hote = null; } }
function ecouter(s, h) { const meme = hote === h && !son.paused; arreter(); if (meme) return; hote = h; son.src0 = s.src; son.src = s.src; h.classList.add('joue'); const j = h.querySelector('.jouer'); if (j) j.innerHTML = PAUSE; son.play().catch(() => { arreter(); annonce('Fichier introuvable'); }); }
son.onended = arreter;
gsap.ticker.add(() => { if (hote && son.duration) hote.querySelector('.lecture').style.width = son.currentTime / son.duration * 100 + '%'; const v = $('#vvid'); if (etat.clip && v.duration) $('#vpos').style.transform = `translateX(${v.currentTime / v.duration * $('#vpiste').clientWidth}px)`; });

/* ---------- Textes d'aperçu partagés ---------- */
const phrase = attente(() => { construire.phrase?.(); $$('.police .ligne').forEach(l => l.textContent = etat.phrase || 'Écris une phrase'); }, 160);
['#texte', '#texte2'].forEach((s, i, t) => { $(s).value = etat.phrase; $(s).oninput = e => { etat.phrase = e.target.value; $(t[1 - i]).value = etat.phrase; phrase(); }; });

/* ---------- Navigation ---------- */
FILS.forEach((f, i) => { const b = el('button', '', net(f.nom)); b.onclick = () => ouvrirFil(i); $('#fils').append(b); });
function curseur() {
  const bas = etat.vue === 'accueil' && $('#v-accueil').scrollTop > innerHeight * .3, b = etat.vue === 'fil' ? $$('#fils button')[etat.fil] : $(`#menu [data-vue="${bas ? 'sorties' : etat.vue}"]`);
  $$('#menu button').forEach(x => x === b ? x.setAttribute('aria-current', 'page') : x.removeAttribute('aria-current'));
  if (curseur.b === b) return; curseur.b = b; gsap.to('#curseur', b ? { y: b.offsetTop, height: b.offsetHeight, opacity: 1, duration: calme ? 0 : .3, ease: 'power3.out', overwrite: true } : { opacity: 0, duration: .2, overwrite: true });
}
const faites = new Set();
function aller(v) {
  if (etat.clip) { $('#vis').hidden = true; etat.clip = null; $('#vvid').pause(); saisie.placeholder = PLACE; }
  const but = v === 'sorties' ? innerHeight * .58 - 8 : 0, vue = v === 'sorties' ? 'accueil' : v, neuve = vue !== etat.vue; if (neuve) arreter();
  etat.vue = vue; $$('.vue').forEach(s => s.classList.toggle('active', s.id === 'v-' + vue));
  if (construire[vue] && !faites.has(vue)) { faites.add(vue); construire[vue](); ScrollTrigger.refresh(); }
  if (vue === 'accueil') gsap.to('#v-accueil', { scrollTop: but, duration: calme || neuve ? 0 : .8, ease: 'power3.inOut', overwrite: true });
  if (neuve && !calme) gsap.fromTo('#v-' + vue, { opacity: 0 }, { opacity: 1, duration: .25, clearProps: 'opacity' });
  curseur(); placer(true); if (v === 'accueil') saisie.focus({ preventScroll: true });
}
$$('#menu [data-vue]').forEach(b => b.onclick = () => aller(b.dataset.vue));
const theme = t => { document.documentElement.dataset.theme = t; $('#theme').textContent = t === 'sombre' ? 'Fond clair' : 'Fond sombre'; garder({ theme: t }); };
$('#anim').textContent = calme ? 'Activer les animations' : 'Couper les animations'; $('#anim').onclick = () => { garder({ calme: !calme }); location.reload(); };
$('#theme').onclick = () => theme(document.documentElement.dataset.theme === 'sombre' ? 'clair' : 'sombre'); theme(garde.theme || 'clair');
addEventListener('resize', attente(() => { mur(true); construire.tout?.(); if (etat.clip) poser(); placer(); ScrollTrigger.refresh(); }, 180));

/* ---------- Ouverture : l'éventail se déploie, une fois ---------- */
document.fonts.load('500 20px Haas').finally(() => {
  $('#v-accueil').classList.add('active'); mur(true); curseur(); placer();
  if (!calme) gsap.from('#mur', { y: innerHeight * .4, duration: 1.1, ease: 'power4.out', clearProps: 'transform' });
  saisie.focus({ preventScroll: true });
});
