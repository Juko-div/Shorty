/* Quand part un clip ? Sa carte se retourne en grandissant : au dos, le jour, l'heure, et ce qui part déjà ce jour-là sur le compte. Le panneau flotte au-dessus de la page, rien ne bouge autour. */
let departOuvert = null; // { cle, e, fermer }
const croixDe = d => `<svg viewBox="0 0 16 16" aria-hidden="true"><path d="${d}"/></svg>`, LANGUE_DATE = LANGUE === 'fr' ? 'fr-FR' : 'en-GB', memeJour = (a, b) => a.toDateString() === b.toDateString();
const reglable = (c, p) => ['scheduled', 'failed'].includes(p.state) && !agites.has(p.key) && !part(p) && !enPause(c, p.account_id);
const carteDe = cle => $$('#registre [data-cle]').find(k => k.dataset.cle === cle);
function retirerDepart() { departOuvert?.e.remove(); departOuvert = null; $$('#registre .parti').forEach(i => i.classList.remove('parti')); }
/* La page vient d'être refaite : le panneau reste s'il a encore un sens, sinon il s'en va. */
function suivreDepart(c) {
  if (!departOuvert) return; const p = c?.clips.flatMap(x => x.posts).find(p => p.key === departOuvert.cle), k = p && carteDe(p.key);
  if (!k || !reglable(c, p)) retirerDepart(); else k.classList.add('parti');
}
function choisirDepart(c, x, p) {
  retirerDepart(); const vue = $('#v-campagnes'), im = carteDe(p.key).querySelector('.im'), ouvertA = Date.now(), quart = 9e5;
  const avantLui = p.held || new Date(p.at) < Date.now() ? null : new Date(p.at); let d = avantLui ? new Date(avantLui) : new Date(Math.ceil((Date.now() + 36e5) / quart) * quart);
  const pris = CAMPAGNES.flatMap(y => y.clips.flatMap(z => z.posts)).filter(q => q.key !== p.key && q.account_id === p.account_id && q.state === 'scheduled' && !q.held).map(q => new Date(q.at)).sort((a, b) => a - b);
  const lundi = t => { const l = new Date(t); l.setHours(0, 0, 0, 0); l.setDate(l.getDate() - (l.getDay() + 6) % 7); return l; }, plus = (t, n) => { const r = new Date(t); r.setDate(r.getDate() + n); return r; };
  const page0 = t => Math.floor(Math.round((lundi(t) - lundi(Date.now())) / 864e5) / 28); let page = page0(d);
  const e = el('div', 'envol', `<div class="recto">${x.picture ? `<img src="${adresse(x.picture)}" alt="">` : ''}</div>`), f = el('form', 'quand', `<header><p>${net(nomClip(x))}</p></header>
    <div class="depart"><strong aria-live="polite"></strong><span class="horloge"><input name="heure" inputmode="numeric" maxlength="2" autocomplete="off" aria-label="${net(T('Hour'))}"><b>:</b><input name="minute" inputmode="numeric" maxlength="2" autocomplete="off" aria-label="${net(T('Minutes'))}"></span></div>
    <div class="mois"><span></span></div><div class="jours"></div><p class="note" aria-live="polite"></p><footer></footer>`);
  f.setAttribute('role', 'dialog'); f.setAttribute('aria-label', T('When {name} leaves', { name: nomClip(x) })); f.tabIndex = -1; f.noValidate = true;
  const [h, m] = [f.elements.heure, f.elements.minute], bouton = (nom, cls, g, dessin) => { const b = geste(nom, g, cls); b.type = 'button'; if (dessin) { b.innerHTML = dessin; b.title = nom; b.setAttribute('aria-label', nom); } return b; };
  const tot = () => d - Date.now() < BIENTOT, deux = n => String(n).padStart(2, '0');
  const regler = (t, voir = true) => { d = t; if (voir) page = Math.max(0, page0(d)); dire(); }, demie = n => regler(new Date((n > 0 ? Math.floor(d / 18e5) + 1 : Math.ceil(d / 18e5) - 1) * 18e5));
  function dire() {
    const n = Math.round((new Date(d).setHours(12) - new Date().setHours(12)) / 864e5), debut = plus(lundi(Date.now()), page * 28), fin = plus(debut, 27), mois = t => t.toLocaleDateString(LANGUE_DATE, { month: 'long' });
    f.querySelector('strong').textContent = n === 0 ? T('Today') : n === 1 ? T('Tomorrow') : d.toLocaleDateString(LANGUE_DATE, { weekday: 'short', day: 'numeric', month: 'short' });
    if (document.activeElement !== h) h.value = deux(d.getHours()); if (document.activeElement !== m) m.value = deux(d.getMinutes());
    f.querySelector('.mois span').textContent = mois(debut) === mois(fin) ? `${mois(debut)} ${fin.getFullYear()}` : `${mois(debut)} – ${mois(fin)} ${fin.getFullYear()}`; f.querySelector('.mois button').disabled = page <= 0;
    const auClavier = f.querySelector('.jours').contains(document.activeElement);
    f.querySelector('.jours').replaceChildren(...Array.from({ length: 7 }, (_, i) => el('i', '', plus(debut, i).toLocaleDateString(LANGUE_DATE, { weekday: 'narrow' }))), ...Array.from({ length: 28 }, (_, i) => {
      const j = plus(debut, i), b = el('button', '', `${j.getDate()}`); b.type = 'button'; b.dataset.jour = j.toDateString(); b.disabled = j < new Date().setHours(0, 0, 0, 0); b.setAttribute('aria-pressed', memeJour(j, d)); b.tabIndex = memeJour(j, d) ? 0 : -1;
      b.setAttribute('aria-label', j.toLocaleDateString(LANGUE_DATE, { weekday: 'long', day: 'numeric', month: 'long' })); if (memeJour(j, new Date())) b.setAttribute('aria-current', 'date'); b.classList.toggle('pris', pris.some(q => memeJour(q, j)));
      b.onclick = () => { const t = new Date(j); t.setHours(d.getHours(), d.getMinutes(), 0, 0); regler(t, false); }; return b;
    }));
    if (auClavier) f.querySelector('.jours [aria-pressed=true]')?.focus({ preventScroll: true });
    const deja = pris.filter(q => memeJour(q, d)), note = f.querySelector('.note'); note.classList.toggle('trop-tot', tot());
    note.textContent = tot() ? REFUS_POST.too_soon : deja.length ? T('Already that day: {hours}', { hours: deja.slice(0, 4).map(heure).join(', ') + (deja.length > 4 ? ` +${deja.length - 4}` : '') }) : T('Nothing else that day on this account');
  }
  /* L'heure s'écrit, ou se règle avec les flèches. Deux chiffres dans les heures, et on passe aux minutes. */
  for (const [i, max, pas] of [[h, 23, 36e5], [m, 59, 3e5]]) {
    i.onfocus = () => i.select(); i.onblur = () => { i.value = deux(i === h ? d.getHours() : d.getMinutes()); };
    i.oninput = () => { i.value = i.value.replace(/\D/g, ''); if (!i.value) return; const v = Math.min(max, +i.value), t = new Date(d); i === h ? t.setHours(v) : t.setMinutes(v); regler(t); if (i === h && i.value.length === 2) m.focus(); };
    i.onkeydown = k => { const s = { ArrowUp: 1, ArrowDown: -1 }[k.key]; if (s) { k.preventDefault(); regler(new Date(+d + s * pas)); i.value = deux(i === h ? d.getHours() : d.getMinutes()); i.select(); } };
  }
  f.querySelector('.jours').onkeydown = k => { const n = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }[k.key]; if (!n) return; k.preventDefault(); const t = plus(d, n); if (t >= new Date().setHours(0, 0, 0, 0)) regler(t); };
  /* Le mouvement : la carte part de sa place, tourne et prend la taille du panneau. Il joue même si Windows coupe les siens, l'utilisateur l'a demandé. */
  const poses = () => { const k = carteDe(p.key)?.querySelector('.im'); if (!k) return null; const a = k.getBoundingClientRect(), v = vue.getBoundingClientRect(), g = a.left - v.left + a.width / 2 - e.offsetLeft - e.offsetWidth / 2, t = a.top - v.top + vue.scrollTop + a.height / 2 - e.offsetTop - e.offsetHeight / 2;
    return [`perspective(1400px) translate(${g}px,${t}px) rotateY(0deg) scale(${a.width / e.offsetWidth},${a.height / e.offsetHeight})`, 'perspective(1400px) translate(0px,0px) rotateY(180deg) scale(1,1)']; };
  let ferme = false; const fermer = async (rendre = true) => {
    if (ferme) return false; ferme = true; const l = poses(); e.classList.remove('pose'); if (l) await e.animate([{ transform: l[1] }, { transform: l[0] }], { duration: 280, easing: 'cubic-bezier(.4,0,.6,1)', fill: 'forwards' }).finished;
    if (departOuvert?.e === e) retirerDepart(); if (rendre) carteDe(p.key)?.querySelector('.pied-k .go')?.focus({ preventScroll: true }); return true;
  };
  f.querySelector('header').append(bouton(T('Close'), 'bulle', () => fermer(), croixDe('M4 4l8 8M12 4l-8 8')));
  f.querySelector('.horloge').prepend(bouton(T('Half an hour earlier'), 'bulle', () => demie(-1), croixDe('M3.5 8h9'))); f.querySelector('.horloge').append(bouton(T('Half an hour later'), 'bulle', () => demie(1), croixDe('M8 3.5v9M3.5 8h9')));
  f.querySelector('.mois').append(bouton(T('Earlier weeks'), 'bulle', () => { page--; dire(); }, croixDe('M9.5 4L5.5 8l4 4')), bouton(T('Later weeks'), 'bulle', () => { page++; dire(); }, croixDe('M6.5 4l4 4-4 4')));
  f.querySelector('footer').append(bouton(T('Publish now'), 'go doux', async () => { if (Date.now() - ouvertA > 400 && await fermer(false)) publier(c, p); }), Object.assign(el('button', 'go', T('Schedule')), { type: 'submit' })); // Un double clic sur « Publier » ne fait rien partir.
  if (!p.held || p.unsure) f.querySelector('footer').append(bouton(T(p.state === 'failed' ? 'Put on hold' : 'Remove the hour'), 'leger', async () => { if (await fermer(false)) deplacer(c, [{ key: p.key, when: 'reserve' }], null, T('Waiting, it leaves when you say so')); }));
  f.onsubmit = async k => { k.preventDefault(); if (tot()) { dire(); return h.focus(); } const at = d, pareil = avantLui && +at === +avantLui && p.state === 'scheduled' && !p.unsure; if (await fermer(pareil) && !pareil) deplacer(c, [{ key: p.key, when: at.toISOString() }], null, T('Leaves: {hour}', { hour: depart(at) })); };
  f.onkeydown = k => { if (k.key === 'Escape') { k.stopPropagation(); fermer(); } };
  e.append(f); vue.append(e); dire(); departOuvert = { cle: p.key, e, fermer };
  const a = im.getBoundingClientRect(), v = vue.getBoundingClientRect(), borne = (n, bas, haut) => Math.max(bas, Math.min(n, haut)); e.style.height = `${f.offsetHeight}px`;
  e.style.left = `${borne(a.left - v.left + a.width / 2 - e.offsetWidth / 2, 12, vue.clientWidth - e.offsetWidth - 12)}px`; e.style.top = `${vue.scrollTop + borne(a.top - v.top + a.height / 2 - e.offsetHeight / 2, 12, vue.clientHeight - e.offsetHeight - 100)}px`;
  const l = poses(); carteDe(p.key).classList.add('parti'); f.focus({ preventScroll: true });
  e.animate([{ transform: l[0] }, { transform: l[1] }], { duration: 460, easing: 'cubic-bezier(.3,.85,.3,1)', fill: 'backwards' }).finished.then(() => { if (!ferme) e.classList.add('pose'); }, () => {});
}
addEventListener('pointerdown', k => { if (departOuvert && !departOuvert.e.contains(k.target)) departOuvert.fermer(false); }, true);
