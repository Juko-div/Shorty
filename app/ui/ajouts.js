/* Ajouter ses fichiers à Shorty depuis sa bibliothèque : des vidéos, des sons ou des musiques. Shorty les copie, l'original reste à sa place. */
const SONORES = ['mp3', 'm4a', 'wav', 'flac', 'ogg'];
const AJOUTS = {
  sources: { sorte: 'video', titre: T('Add videos'), genre: T('Videos'), types: ['mp4', 'mov', 'mkv', 'webm', 'm4v', 'avi', 'mts', 'm2ts', 'ts', 'mpeg', 'mpg', 'mxf'] },
  sons: { sorte: 'sound', titre: T('Add sounds'), genre: T('Sounds'), types: SONORES },
  musique: { sorte: 'music', titre: T('Add music'), genre: T('Music'), types: SONORES }
};
const court = n => n.length > 42 ? n.slice(0, 28) + '…' + n.slice(-12) : n;
const REFUS = {
  format: (n, a) => T(a.sorte === 'video' ? '{name} is not a video Shorty can read' : '{name} is not a sound Shorty can read', { name: n }),
  long: n => T('{name} is longer than 30 seconds, add it to Music', { name: n }),
  room: n => T('Not enough space on the disk for {name}', { name: n }),
  copy: n => T('{name} could not be copied', { name: n })
};
async function ajouter(vue, fichiers) {
  const a = AJOUTS[vue], b = $(`[data-ajout=${vue}]`), dit = b.querySelector('span'), nom = dit.textContent; if (!fichiers.length) return;
  if (b.disabled) return annonce(T('Files are already being added'));
  b.disabled = true; let r;
  try {
    const number = await moteur({ demande: 'add', kind: a.sorte, files: fichiers });
    while (!(r = await moteur({ demande: 'added', number })).over) { dit.textContent = T('Adding, {n}%', { n: r.size ? Math.min(99, Math.floor(r.copied / r.size * 100)) : 0 }); await pause(300); }
  } catch (e) { return annonce(enClair(e)); } finally { b.disabled = false; dit.textContent = nom; }
  if (vue === 'sources') { dossier = TOUTES; await lireSources(true); } else if (r.added.length && etat.vue === vue) suivi[vue]();
  const n = r.added.length, un = court((r.added[0] || r.known[0] || '').split('/').pop());
  if (r.refused.length) { const [x] = r.refused, t = REFUS[x.why](court(x.name), a); annonce(r.refused.length > 1 ? T('{n} files not added. {text}', { n: r.refused.length, text: t }) : t); }
  else if (!n) annonce(T('Already in Shorty: {name}', { name: un }));
  else if (vue !== 'sources') annonce(n > 1 ? T('{n} files added', { n }) : T('Added: {name}', { name: un })); // Une vidéo s'annonce déjà en arrivant.
  if (r.added.length || r.known.length) montrerAjout(vue, r.added[0] || r.known[0]);
}
/* La page va jusqu'au fichier ajouté et l'entoure un instant. */
async function montrerAjout(vue, fichier) {
  const video = () => SOURCES.find(s => s.chemin === fichier), case_ = () => vue === 'sources' ? $(`#sources .carte[data-id="${video()?.id}"]`) : ecoutes.get(fichier)?.e;
  for (let i = 0; i < 25 && !(case_()?.isConnected && (vue !== 'sources' || video().vignette)); i++) await pause(150); // Les cartes sont refaites quand la petite image arrive.
  if (etat.vue !== vue || etat.clip || !case_()?.isConnected) return;
  if (vue === 'musique') $('#cherche').value = ''; $(vue === 'sons' ? '#types button' : '#genres button')?.click();
  const e = case_(), { top, bottom } = e.getBoundingClientRect(); if (top < BARRE + 60 || bottom > innerHeight - 110) e.scrollIntoView({ block: 'center', behavior: calme ? 'auto' : 'smooth' }); e.classList.add('ajoute'); setTimeout(() => e.classList.remove('ajoute'), 2600);
}
const choisir = (titre, nom, extensions) => window.__TAURI__.core.invoke('plugin:dialog|open', { options: { multiple: true, title: titre, filters: [{ name: nom, extensions }] } }).then(f => [f].flat().filter(Boolean)).catch(e => { annonce(enClair(e)); return []; });
$$('[data-ajout]').forEach(b => b.onclick = async () => { const a = AJOUTS[b.dataset.ajout]; ajouter(b.dataset.ajout, await choisir(a.titre, a.genre, a.types)); });
$('#joindre').onclick = async () => { (await choisir(T('Attach a video or a brief'), T('Videos and documents'), ['mp4', 'mov', 'mkv', 'webm', 'avi', 'm4v', 'mp3', 'wav', 'png', 'jpg', 'jpeg', 'webp', 'pdf', 'txt', 'md', 'docx'])).forEach(fichier); saisie.focus(); };

/* Un fichier glissé sur la boîte part avec le message. Glissé sur une de ces pages, il entre dans la bibliothèque. */
const surBoite = p => { const r = boite.getBoundingClientRect(), x = p.x / devicePixelRatio, y = p.y / devicePixelRatio; return x >= r.left && x <= r.right && y >= r.top && y <= r.bottom; };
const surPage = p => !!AJOUTS[etat.vue] && !etat.clip && !surBoite(p);
const survol = (page, dedans) => { $('#main').classList.toggle('survol', dedans && page); boite.classList.toggle('survol', dedans && !page); };
for (const [nom, geste] of [['enter', p => survol(surPage(p.position), true)], ['over', p => survol(surPage(p.position), true)], ['leave', () => survol(false, false)], ['drop', p => {
  survol(false, false); if (surPage(p.position)) return ajouter(etat.vue, p.paths); p.paths.forEach(fichier); saisie.focus();
}]]) window.__TAURI__.event.listen('tauri://drag-' + nom, e => geste(e.payload));
