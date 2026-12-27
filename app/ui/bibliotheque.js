/* La bibliothèque : tout vient de Shorty. Une page montre tout de suite ce qui existe, et ses aperçus se remplissent quand Shorty les a dessinés. */
const util = (j, d) => joindre(j, d), dites = {}, pause = ms => new Promise(ok => setTimeout(ok, ms));
/* Demande une liste et la suit. « tout » la pose, « piece » complète une case déjà posée. On redemande tant qu'un aperçu manque et que la page est ouverte. */
async function suivreListe(demande, { liste = r => r, tout, piece, manque }) {
  const s = dites[demande] ||= { noms: null, vus: new Map(), tour: 0 }, cle = x => x.file || x.name || x.family, moi = ++s.tour, vue = etat.vue, page = $('#v-' + vue); page.classList.toggle('attend', !s.noms);
  for (let sans = 0; sans < 60 && s.tour === moi && etat.vue === vue; sans++) {
    let r; try { r = await moteur({ demande }); } catch (e) { page.classList.remove('attend'); return annonce(enClair(e)); }
    if (s.tour !== moi) return; page.classList.remove('attend'); const l = liste(r), noms = JSON.stringify(l.map(cle));
    if (noms !== s.noms) { s.noms = noms; s.vus.clear(); await tout(l, r); }
    for (const x of l) { const n = JSON.stringify(x); if (s.vus.get(cle(x)) !== n) { s.vus.set(cle(x), n); piece?.(x, r); sans = 0; } }
    if (!manque || !manque(l, r)) return; await pause(700);
  }
}
/* Les trois images d'essai, prises dans les vidéos de la personne. Shorty les choisit la première fois. */
async function lireScenes() { for (let i = 0; i < 40; i++) { const s = await moteur({ demande: 'scenes' }); if (s) return s; await pause(500); } return []; }
const suivi = {};
construire.relire = vue => suivi[vue]?.();

const pageSousTitres = async () => {
  const g = $('#styles'); let STYLES, SCENES; g.replaceChildren(el('p', 'vide', T('Shorty is preparing the previews…')));
  try { [STYLES, SCENES] = await Promise.all([stylesDeShorty(), lireScenes()]); } catch (e) { faites.delete('soustitres'); g.textContent = enClair(e); return; }
  g.replaceChildren(); const cartesS = STYLES.map(s => {
    const c = el('article', 'style', `<div class="media"><img alt=""><div class="scene"></div><button class="utiliser">${T('Use')}</button></div><span class="nom" style="display:block;padding:10px 2px 0">${net(s.nom)}</span><span class="quoi" style="color:var(--doux);font-size:13.5px;line-height:1.35;display:block;padding:2px">${net(s.quoi)}</span>`);
    c.s = s; c.querySelector('.utiliser').onclick = () => util({ nom: T('{name} captions', { name: s.nom }), ref: `style de sous-titres animés « ${s.id} »`, pic: 'Aa', css: 'font-weight:500' }, c.firstChild);
    c.onmouseenter = () => { chef.main = c; chef.joue(c); }; c.onmouseleave = () => { chef.main = null; }; return c;
  }); g.append(...cartesS);
  const vues = new Set(), oeil = new IntersectionObserver(l => l.forEach(x => x.isIntersecting ? vues.add(x.target) : vues.delete(x.target)), { root: $('#v-soustitres'), threshold: .6 }); cartesS.forEach(c => oeil.observe(c));
  /* Un seul aperçu bouge à la fois : léger pour le PC, calme pour l'œil. */
  const chef = { main: null, ici: null, i: -1, joue(c) { if (chef.ici && chef.ici !== c) chef.ici.tl?.repos(); chef.ici = c; c.tl?.restart(); },
    suite() { if (etat.vue !== 'soustitres') return chef.ici?.tl?.stop(); if (etat.clip || document.hidden || calme) return; if (chef.ici?.tl?.isActive()) return; if (chef.main) return chef.joue(chef.main); const t = cartesS.filter(c => vues.has(c)); if (!t.length) return; chef.i = (t.indexOf(chef.ici) + 1) % t.length; chef.joue(t[chef.i]); } };
  setInterval(() => chef.suite(), 350);
  let tard = false; // Ailleurs, on attend le retour sur la page : refaire ces aperçus occuperait Shorty pour rien.
  const tout = () => { if (tard = etat.vue !== 'soustitres') return; cartesS.forEach(c => { c.tl?.kill(); c.tl = composer(c.querySelector('.scene'), c.s, etat.phrase || T('Write a sentence'), etat.fort, etat.fond); }); };
  suivi.soustitres = () => { if (tard) tout(); };
  const forts = () => { const m = etat.phrase.trim().split(/\s+/); $('#forts').replaceChildren(...m.map((w, i) => { const b = el('button', '', net(w)); b.setAttribute('aria-pressed', i === etat.fort); b.onclick = () => { etat.fort = i; forts(); tout(); }; return b; })); };
  /* Le texte évite la personne de l'image, comme dans un vrai clip : changer d'image refait les aperçus. */
  const fond = s => { etat.fond = s.id; cartesS.forEach(c => { c.querySelector('img').src = adresse(s.tall); }); $$('#fonds button').forEach(b => b.setAttribute('aria-pressed', b.dataset.f === s.id)); };
  SCENES.forEach((s, i) => { const b = el('button', '', `<img src="${adresse(s.tall)}" alt="">`); b.dataset.f = s.id; b.setAttribute('aria-label', T('Picture {n}', { n: i + 1 })); b.onclick = () => { fond(s); tout(); }; $('#fonds').append(b); });
  construire.phrase = () => { const m = etat.phrase.trim().split(/\s+/); etat.fort = m.reduce((a, w, i) => w.length >= m[a].length ? i : a, 0); forts(); tout(); };
  construire.tout = tout; if (SCENES.length) fond(SCENES[0]); forts(); tout(); ScrollTrigger.refresh();
};

const nomPolice = f => 'p_' + f.replace(/\W/g, '_');
suivi.polices = () => suivreListe('fonts', { tout(l) {
  document.fonts.forEach(f => { if (f.family.startsWith('p_')) document.fonts.delete(f); });
  l.flatMap(p => p.styles).forEach(s => document.fonts.add(new FontFace(nomPolice(s.file), `url("${adresse(s.file)}")`, { display: 'block' })));
  const file = l.map(p => p.styles[0].file); (function suite() { const f = file.shift(); if (f) document.fonts.load(`20px ${nomPolice(f)}`).finally(() => setTimeout(suite, 30)); })(); // Une police à la fois, avant qu'on y arrive.
  const h = $('#polices'), oeil = new IntersectionObserver(l => l.forEach(x => { if (x.isIntersecting) { x.target.choisir(0); oeil.unobserve(x.target); } }), { root: $('#v-polices'), rootMargin: '300px' });
  h.replaceChildren(...l.map(({ family, styles }, k) => {
    const r = el('div', 'police', `<div class="info"><span>${net(family)}</span><span class="graisses">${styles.map(s => `<button>${net(s.name)}</button>`).join('')}</span><button class="prendre">${T('Use')}</button></div><div class="ligne"></div>`), l = r.lastChild, b = $$('.graisses button', r); let i = 0;
    r.choisir = n => { i = n; l.style.fontFamily = `${nomPolice(styles[n].file)},Haas`; b.forEach((x, q) => x.setAttribute('aria-pressed', q === n)); }; b.forEach((x, n) => x.onclick = () => r.choisir(n));
    l.textContent = etat.phrase || T('Write a sentence'); r.querySelector('.prendre').onclick = () => util({ nom: `${family} ${styles[i].name}`, ref: `police ${family} ${styles[i].name} (${styles[i].file})`, pic: 'Aa', css: `font-family:${nomPolice(styles[i].file)}` }, l); oeil.observe(r); return r;
  }));
  if (!calme) $$('.police .ligne', h).forEach((x, k) => gsap.fromTo(x, { x: k % 2 ? 110 : 0 }, { x: k % 2 ? 0 : 80, ease: 'none', scrollTrigger: { trigger: x.parentNode, scroller: '#v-polices', start: 'top bottom', end: 'bottom top', scrub: .4 } }));
  ScrollTrigger.refresh();
} });

const teinte = { i: 0, scene: 0, looks: [], scenes: [] };
const nomCouleur = n => NOMS_COULEURS[n] || net(n.replace(/-STD$/, '').replace(/_/g, ' '));
function peindreCouleurs() {
  const { looks, scenes, scene } = teinte, c = looks[teinte.i]; if (!c) return; const s = scenes?.[scene], fait = c.pictures && s, table = !!c.color.lut;
  $('#etalon').classList.toggle('attend', !fait); if (s) $('#avant').src = adresse(s.wide); if (fait) $('#apres').src = adresse(c.pictures[scene] + '.webp');
  $('#lutnom').textContent = NOMS_COULEURS[c.name] || c.name.replace(/-STD$/, '').replace(/_/g, ' '); $('.force').hidden = !table; $('#apres').style.opacity = table ? $('#force').value / 100 : 1; $('#lututil').disabled = !!c.problem;
  $$('#luts button').forEach((b, k) => { const x = looks[k], v = x.pictures ? adresse(x.pictures[scene] + '_small.webp') : ''; b.setAttribute('aria-pressed', k === teinte.i); b.title = x.problem ? T('Shorty cannot read this table') : ''; if (v && b.vue !== v) { b.vue = v; b.querySelector('img').src = v; } });
  if (scenes && $('#scenes').childElementCount !== scenes.length) $('#scenes').replaceChildren(...scenes.map((s, k) => { const b = el('button', '', `<img src="${adresse(s.wide)}" alt="">`); b.setAttribute('aria-label', T('Picture {n}', { n: k + 1 })); b.onclick = () => { teinte.scene = k; peindreCouleurs(); }; return b; }));
  $$('#scenes button').forEach((b, k) => b.setAttribute('aria-pressed', k === scene));
}
suivi.couleurs = () => suivreListe('colours', { liste: r => r.looks, manque: (l, r) => !r.scenes || r.scenes.length && l.some(x => !x.pictures && !x.problem),
  tout(l) { teinte.i = 0; $('#luts').replaceChildren(...l.map((x, k) => { const b = el('button', '', `<span class="vig"><img alt=""></span>${nomCouleur(x.name)}`); b.onclick = () => { teinte.i = k; peindreCouleurs(); }; return b; })); },
  piece(x, r) { teinte.looks = r.looks; teinte.scenes = r.scenes; requestAnimationFrame(peindreCouleurs); } });
function pageCouleurs() {
  const apres = $('#apres'), pos = { p: 100 }, pose = () => { apres.style.clipPath = `inset(0 0 0 ${pos.p}%)`; $('#lame').style.left = pos.p + '%'; };
  const vers = gsap.quickTo(pos, 'p', { duration: calme ? 0 : .35, ease: 'power3', onUpdate: pose });
  $('#etalon').addEventListener('pointermove', e => { const r = $('#etalon').getBoundingClientRect(); vers((e.clientX - r.left) / r.width * 100); });
  $('#force').oninput = e => { apres.style.opacity = e.target.value / 100; $('#forceval').textContent = e.target.value; };
  $('#lututil').onclick = () => { const c = teinte.looks[teinte.i], f = +$('#force').value, img = c.pictures && adresse(c.pictures[teinte.scene] + '_small.webp'); util({ nom: c.color.lut ? T('{name} at {n}%', { name: $('#lutnom').textContent, n: f }) : $('#lutnom').textContent, ref: `couleur ${JSON.stringify(c.color.lut ? { ...c.color, lut_strength: f / 100 } : c.color)}`, img, pic: '◐' }, $$('#luts button')[teinte.i].firstChild); };
  const b = $('#luts'), glisse = () => { const W = b.clientWidth; $$('img', b).forEach(m => { const r = m.parentNode.getBoundingClientRect(); m.style.transform = `translateX(${-19 * Math.max(0, Math.min(1, (r.left - b.getBoundingClientRect().left) / W))}%)`; }); }; b.addEventListener('scroll', glisse, { passive: true });
  b.addEventListener('wheel', e => { if (Math.abs(e.deltaY) > Math.abs(e.deltaX)) { b.scrollLeft += e.deltaY; e.preventDefault(); } }, { passive: false });
  pose(); vers(50); suivi.couleurs().then(glisse);
}

const nomCadre = c => NOMS_CADRES[c] || c.replace(/^window_/, '').replace(/_/g, ' ').replace(/^./, l => l.toUpperCase()), cadres = new Map();
construire.ranger = () => {
  if (!cadres.size) return; const ins = colonnes($('#cadres'), [...cadres.values()], nbCol());
  if (!calme) ins.forEach((c, i) => gsap.fromTo(c, { y: VITESSE[i % 5] * .7 }, { y: 0, ease: 'none', scrollTrigger: { scroller: '#v-cadres', trigger: '#cadres', start: 'top bottom', end: 'max', scrub: true } }));
};
suivi.cadres = () => suivreListe('frames', { manque: l => l.some(x => !x.picture),
  tout(l) { cadres.clear(); l.forEach(x => {
    const n = net(nomCadre(x.name)), e = el('article', 'cadre', `<div class="media"><img alt=""><button class="utiliser">${T('Use')}</button></div><span style="display:block;padding:9px 2px">${n}</span>`); e.title = x.description;
    e.querySelector('button').onclick = () => util({ nom: T('{name} frame', { name: nomCadre(x.name) }), ref: `cadre « ${x.name} »`, img: e.querySelector('img').src, pic: '▢' }, e.firstChild); cadres.set(x.name, e);
  }); construire.ranger(); ScrollTrigger.refresh(); },
  piece(x) { if (x.picture) cadres.get(x.name).querySelector('img').src = adresse(x.picture); } });

/* Un son ou une musique, avec sa forme dès qu'elle est lue. */
const PLATE = Array(48).fill(6), ecoutes = new Map(), secondes = d => d == null ? '' : `${virgule(d.toFixed(d < .1 ? 2 : 1))} s`;
const enEcoute = x => ({ nom: x.name, src: adresse(x.file), duree: x.duration || 0, moment: x.hit, onde: x.wave || PLATE });
const onglets = (hote, noms, choisir) => { hote.replaceChildren(...noms.map(([nom, n]) => { const b = el('button', '', `${nom}<i>${n}</i>`); b.dataset.type = nom; b.onclick = () => montrer(nom, true); return b; })); const montrer = (nom, clic) => { arreter(); $$('button', hote).forEach(b => b.setAttribute('aria-pressed', b.dataset.type === nom)); choisir(nom, clic); }; montrer(noms[0][0]); };
suivi.sons = () => suivreListe('sounds', { manque: l => l.some(x => !x.wave),
  tout(l) { // Un rayon par type de son, des cases toutes pareilles, rangées sur la même grille.
    const h = $('#sons'), nomme = n => { n = n.split('/').pop().replace(/_/g, ' ').replace(/ 0+1$/, ''); return n[0].toUpperCase() + n.slice(1); }, rayon = x => (RAYONS.find(([, r]) => r.test(x.use)) || [T('Other')])[0];
    const pleins = [...RAYONS.map(([n]) => n), T('Other')].map(n => [n, l.filter(x => rayon(x) === n)]).filter(([, l]) => l.length); h.replaceChildren(...pleins.map(([nom, l]) => {
      const p = el('section', 'rayon', `<h2>${nom}</h2><div class="blocs"></div>`); p.dataset.type = nom; l.forEach(x => {
        const n = net(nomme(x.name)), s = enEcoute(x), b = el('div', 'son', `<button class="onde" aria-label="${T('Listen to {name}', { name: n })}">${onde(s.onde)}<i class="moment" title="${T('The moment that lands on the word')}" style="left:calc(9px + (100% - 18px) * ${x.hit / x.duration})"></i></button><div class="nom"><span>${n}</span><i>${secondes(x.duration)}</i></div><button class="plus" aria-label="${T('Use {name}', { name: n })}">${PLUS}</button>`);
        b.firstChild.onclick = () => ecouter(s, b); b.querySelector('.plus').onclick = () => util({ nom: nomme(x.name), pic: '♪', ref: `son « ${x.name} »` }, b.firstChild); p.lastChild.append(b); ecoutes.set(x.file, { s, e: b });
      }); return p;
    }));
    onglets($('#types'), [[T('All'), l.length], ...pleins.map(([n, l]) => [n, l.length])], (nom, clic) => { $$('.rayon', h).forEach(r => { r.hidden = nom !== T('All') && r.dataset.type !== nom; }); $('#v-sons').scrollTop = 0; if (clic && !calme) gsap.fromTo($$('.rayon:not([hidden]) .son', h), { opacity: 0, y: 8 }, { opacity: 1, y: 0, duration: .25, stagger: .015, ease: 'power2.out', clearProps: 'all' }); });
  }, piece: x => entendue(x) });
suivi.musique = () => suivreListe('music', { manque: l => l.some(x => !x.wave),
  tout(l) {
    const h = $('#musiques'), nomme = n => n.replace(/^\d+ (?=.* - 45s$)/, '').replace(/ - 45s$/, ''), genres = x => x.uses.length ? x.uses.map(u => NOMS_USAGES[u] || u) : [T('Other')];
    h.replaceChildren(...l.map(x => {
      const nom = nomme(x.name), s = enEcoute(x), r = el('div', 'titre', `<button class="jouer" aria-label="${T('Listen to {name}', { name: net(nom) })}">${LIRE}</button><b title="${net(genres(x).join(', '))}">${net(nom)}</b><div class="onde">${onde(s.onde, 1)}</div><i>${x.duration ? temps(x.duration) : ''}</i><button class="util" aria-label="${T('Use {name}', { name: net(nom) })}">${PLUS}</button>`);
      r.firstChild.onclick = () => ecouter(s, r); r.querySelector('.onde').onpointerdown = e => { const o = e.currentTarget, va = x => { const b = o.getBoundingClientRect(); if (s.duree) son.currentTime = Math.max(0, Math.min(.999, (x - b.left) / b.width)) * s.duree; }; if (hote !== r) ecouter(s, r); va(e.clientX); o.setPointerCapture(e.pointerId); o.onpointermove = m => va(m.clientX); o.onpointerup = () => o.onpointermove = null; };
      r.querySelector('.util').onclick = () => util({ nom, ref: `musique « ${x.name} » (${x.file})`, pic: '♪' }, r.querySelector('b')); r.cle = nom.toLowerCase(); r.genres = genres(x); ecoutes.set(x.file, { s, e: r }); return r;
    }));
    let genre = T('All'); const trier = () => { const q = $('#cherche').value.trim().toLowerCase(); $$('.titre', h).forEach(r => { r.hidden = !(r.cle.includes(q) && (genre === T('All') || r.genres.includes(genre))); }); }; $('#cherche').oninput = trier;
    const noms = [...new Set(l.flatMap(genres))].map(g => [net(g), l.filter(x => genres(x).includes(g)).length]).sort((a, b) => (a[0] === T('Other')) - (b[0] === T('Other')) || b[1] - a[1]);
    onglets($('#genres'), [[T('All'), l.length], ...noms], nom => { genre = nom; trier(); $('#v-musique').scrollTop = 0; });
  }, piece: x => entendue(x) });
function entendue(x) { // La vraie forme remplace la ligne plate.
  const { s, e } = ecoutes.get(x.file); if (!x.wave || s.onde === x.wave) return; const longue = e.classList.contains('titre'); s.onde = x.wave; if (longue) { s.duree = x.duration; e.querySelector(':scope > i').textContent = temps(x.duration); }
  if (hote === e) force = new Float32Array(x.wave.length); e.querySelector('.onde svg').outerHTML = onde(x.wave, longue);
}
function onde(o, fin) { const n = o.length; return `<svg viewBox="0 0 ${n * 3} 100" preserveAspectRatio="none" aria-hidden="true"><path d="${o.map((v, i) => { const h = Math.max(3, v * .82); return `M${i * 3 + .6} ${50 - h / 2}h${fin ? 1.5 : 1.8}v${h}h-${fin ? 1.5 : 1.8}z`; }).join('')}"/></svg>`; }
Object.assign(construire, { soustitres: pageSousTitres, couleurs: pageCouleurs, polices: suivi.polices, cadres: suivi.cadres, sons: suivi.sons, musique: suivi.musique });

/* ---------- Écoute : l'onde se remplit, et les barres se lèvent là où le son passe ---------- */
const son = new Audio(), toile = el('canvas', 'joueur'); let hote, piste, force;
function arreter() {
  son.pause(); if (!hote) return; const h = hote; hote = null; h.classList.remove('joue', 'frappe');
  const j = h.querySelector('.jouer'), t = h.querySelector(':scope > i'); if (j) j.innerHTML = LIRE; if (t) t.textContent = temps(piste.duree); toile.remove();
}
function ecouter(s, h) {
  if (hote === h) { const j = h.querySelector('.jouer'); if (son.paused) son.play(); else son.pause(); if (j) j.innerHTML = son.paused ? LIRE : PAUSE; return; }
  arreter(); hote = h; piste = s; force = new Float32Array(s.onde.length); son.src = s.src; h.classList.add('joue'); h.querySelector('.onde').append(toile);
  const j = h.querySelector('.jouer'); if (j) j.innerHTML = PAUSE; son.play().catch(e => { if (e.name === 'AbortError') return; arreter(); annonce(T('File not found')); });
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
gsap.ticker.add(() => { if (hote) dessiner(); });
