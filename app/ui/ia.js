/* Le lien avec Claude et ChatGPT. Chacun parle sa langue : ce fichier en fait les mêmes nouvelles pour la conversation.
   Nouvelles : session(id), texte(cle, ajout), entier(cle, texte), etape(id, nom, detail), fini(id, bien), accord(id, quoi, detail, repondre), range(id), fin(souci). */
window.NOMS_IA = { claude: 'Claude', chatgpt: 'ChatGPT' };

/* Une commande de Shorty dite en mots simples. */
const GESTES = [[/^campaign run/, T('Makes the clips')], [/^campaign/, T('Reads the campaign')], [/^clip show/, T('Looks at the clip')], [/^clip preview/, T('Prepares a preview')], [/^clip edit/, T('Fixes the clip')], [/^people/, T('Finds the people of the video')], [/^list/, T('Looks for the videos')], [/^download/, T('Downloads the video')], [/^(auto|transcribe|analyze)/, T('Transcribes the video')], [/^(render|batch)/, T('Makes the clips')], [/^curat|^prepare-captions/, T('Prepares the choice of moments')], [/^qa/, T('Checks the clips')], [/^inspect/, T('Looks at the pictures')], [/^captions/, T('Writes the caption')], [/^(templates|formats|effects|sounds)/, T('Looks through the styles')], [/^clean/, T('Cleans temporary files')], [/^publish check(\s|$)/, T('Checks the calendar')], [/^publish send(\s|$)/, T('Schedules the posts of this calendar')], [/^publish links(\s|$)/, T('Reads the links of the posts')]];
const nomFichier = f => String(f || '').split(/[\\/]/).pop();
/* Retire l'enveloppe du shell que Codex met autour d'une commande. Seulement un shell de Windows, donné par son chemin entier, et rien avant ni après :
   ce qui reste sert à décider et à demander l'accord, il ne doit rien cacher. */
const SHELL_CONNU = /^"?c:\\+(?:program files\\+powershell\\+7\\+pwsh|windows\\+system32\\+windowspowershell\\+v1\.0\\+powershell)\.exe"?(?: -NoProfile)? -Command (['"])((?:(?!\1)[^])*)\1$/i;
window.sansShell = c => { const m = String(c).trim().match(SHELL_CONNU); return m ? m[2] : String(c); };
/* Une seule commande de Shorty, écrite en entier et sans rien accroché derrière. Rend ce qui suit « shorty.py », ou rien. Le libellé et l'accord se fient à la même lecture. */
const plat = f => String(f || '').replace(/\\/g, '/').replace(/\/+$/, '').toLowerCase();
const suiteShorty = c => {
  const m = sansShell(c).trim().match(/^(?:&\s*)?(["']?)([^"']*?)\.venv[\\/]Scripts[\\/]python\.exe\1 +-B +(?:\.[\\/])?shorty\.py +([^\s;&|<>`$(){}]+(?: [^;&|<>`$(){}\r\n]*)?)$/i);
  return m && (/^(\.[\\/])?$/.test(m[2]) || /[^\\/][\\/]$/.test(m[2]) && plat(m[2]) === plat(SHORTY.maison)) ? m[3].trim() : null; // Rien, « ./ », ou le dossier entier de Shorty : « /.venv » est ailleurs.
};
/* `dossier` : d'où part la commande, quand l'IA le dit. Ailleurs, « shorty.py » n'est pas celui de Shorty. */
const chezShorty = dossier => !!plat(dossier) && plat(dossier) === plat(SHORTY.maison);
window.direCommande = (c, dossier = SHORTY.maison) => { const s = chezShorty(dossier) && suiteShorty(c); return s ? (GESTES.find(([r]) => r.test(s)) || [, T('Uses Shorty')])[1] : T('Runs a command'); };
/* Les commandes de Shorty lancées sans demander. Le premier mot doit être écrit tel quel : « clean », qui supprime des fichiers, « publish », qui sert à publier, « rewards », qui ouvre le compte Content Rewards, et tout mot absent d'ici se demandent. */
const PERMISES = 'analyze auto batch bleep campaign captions clip compact curate curate-check curate-fix curation-frames detect-subs download effects formats info inspect list people prepare-captions qa render render-editorial sounds templates transcribe'.split(' ');
window.commandeShorty = (c, dossier) => {
  const s = suiteShorty(c); return !!s && PERMISES.includes(s.split(/\s/)[0]) && chezShorty(dossier);
};
const direOutil = (o, e) => ({ Bash: () => /shorty\.py/.test(e.command) ? direCommande(e.command) : e.description || T('Runs a command'), PowerShell: () => /shorty\.py/.test(e.command) ? direCommande(e.command) : e.description || T('Runs a command'), Read: () => T('Reads {name}', { name: nomFichier(e.file_path) }), Write: () => T('Writes {name}', { name: nomFichier(e.file_path) }), Edit: () => T('Changes {name}', { name: nomFichier(e.file_path) }), Glob: () => T('Looks for a file'), Grep: () => T('Searches the files'), WebFetch: () => T('Reads a web page'), WebSearch: () => T('Searches the web'), Task: () => e.description || T('Hands over part of the work'), Agent: () => e.description || T('Hands over part of the work'), Skill: () => T('Opens a guide') }[o] || (() => o))();
const detailOutil = e => e.command || e.file_path || e.url || e.query || e.pattern || e.description || JSON.stringify(e);

const ias = new Map(); // Les conversations ouvertes, par identifiant.
const lancer = (nom, args) => window.__TAURI__.core.invoke(nom, args);
const ecrire = (cle, message) => lancer('ia_ecrire', { cle, message });

/* ---------- Claude Code ---------- */
function parlerClaude(s) {
  let n = 0, ici = null;
  return {
    async envoyer(texte) { await ecrire(s.cle, { type: 'user', message: { role: 'user', content: texte } }); },
    arreter() { ecrire(s.cle, { type: 'control_request', request_id: 'stop' + Date.now(), request: { subtype: 'interrupt' } }).catch(() => {}); },
    recevoir(m) {
      const dit = s.dit;
      if (m.type === 'system' && m.subtype === 'init') return dit.session(m.session_id);
      if (m.type === 'control_request' && m.request?.subtype === 'can_use_tool') {
        const r = m.request, rendre = oui => ecrire(s.cle, { type: 'control_response', response: { subtype: 'success', request_id: m.request_id, response: oui ? { behavior: 'allow', updatedInput: r.input } : { behavior: 'deny', message: 'La personne a refusé cette action. Continue sans elle, ou explique ce qui bloque.' } } });
        return dit.accord(m.request_id, direOutil(r.tool_name, r.input), detailOutil(r.input), rendre);
      }
      if (m.type === 'control_cancel_request') return dit.range(m.request_id);
      if (m.type === 'user') return [m.message?.content].flat().forEach(c => { if (c?.type === 'tool_result') dit.fini(c.tool_use_id, !c.is_error); });
      if (m.type === 'result') { ici = null; return dit.fin(m.is_error && m.subtype !== 'error_during_execution' ? String(m.result || m.subtype) : ''); }
      if (m.parent_tool_use_id) return; // Ce que dit un assistant de l'assistant reste entre eux.
      if (m.type === 'stream_event') { const e = m.event; if (e.type === 'content_block_start' && e.content_block.type === 'text') ici = 't' + ++n; if (e.type === 'content_block_delta' && e.delta.type === 'text_delta') dit.texte(ici ||= 't' + ++n, e.delta.text); return; }
      if (m.type === 'assistant') m.message.content.forEach(c => { if (c.type === 'text') { dit.entier(ici || 't' + ++n, c.text); ici = null; } if (c.type === 'tool_use') dit.etape(c.id, direOutil(c.name, c.input), detailOutil(c.input)); });
    }
  };
}

/* ---------- ChatGPT, par Codex ---------- */
function parlerChatgpt(s) {
  let n = 0, tour = null; const attend = new Map(), demander = (method, params) => new Promise((ok, non) => { const id = ++n; attend.set(id, [ok, non]); ecrire(s.cle, { method, id, params }).catch(non); });
  const pret = (async () => {
    await 0; await demander('initialize', { clientInfo: { name: 'shorty_app', title: 'Shorty', version: '0.1.0' } }); await ecrire(s.cle, { method: 'initialized', params: {} });
    /* Les connexions personnelles de Codex ne servent pas à Shorty : on ne les démarre pas. */
    const { config } = await demander('config/read', { includeLayers: false }), eteints = Object.fromEntries(Object.keys(config.mcp_servers || {}).map(x => [`mcp_servers.${x}.enabled`, false]));
    const base = { cwd: `${s.place.maison}\\temp`, approvalPolicy: 'on-request', sandbox: 'workspace-write', config: eteints, developerInstructions: `${s.place.consigne}\nTes commandes partent du dossier de Shorty : donne-le comme dossier de travail à chaque commande.` };
    const { thread } = await (s.reprise ? demander('thread/resume', { ...base, threadId: s.reprise, excludeTurns: true }) : demander('thread/start', base)); s.dit.session(thread.id); return thread.id;
  })();
  pret.catch(() => {});
  const fait = { commandExecution: i => [direCommande(i.command, i.cwd || ''), sansShell(i.command)], fileChange: i => [T('Changes {name}', { name: nomFichier(i.changes?.[0]?.path) || T('a file') }), (i.changes || []).map(c => c.path).join('\n')], webSearch: i => [T('Searches the web'), i.query], mcpToolCall: i => [T('Uses {name}', { name: i.tool }), ''], imageView: i => [T('Looks at {name}', { name: nomFichier(i.path) }), i.path], collabToolCall: () => [T('Hands over part of the work'), ''] };
  const chemins = new Map();
  return {
    async envoyer(texte) {
      const threadId = await pret, r = await demander('turn/start', { threadId, input: [{ type: 'text', text: texte }], approvalPolicy: 'on-request', sandboxPolicy: { type: 'workspaceWrite', writableRoots: s.place.ecrire, networkAccess: true } }); tour = { threadId, turnId: r.turn.id };
    },
    arreter() { if (tour) demander('turn/interrupt', tour).catch(() => {}); },
    recevoir(m) {
      const dit = s.dit, p = m.params || {};
      if (m.id != null && !m.method) { const a = attend.get(m.id); attend.delete(m.id); return m.error ? a?.[1](new Error(m.error.message)) : a?.[0](m.result); }
      if (m.id != null) { // Codex demande quelque chose.
        const rendre = oui => ecrire(s.cle, { id: m.id, result: { decision: oui ? 'accept' : 'decline' } });
        if (m.method === 'item/commandExecution/requestApproval') return p.command && !p.networkApprovalContext && commandeShorty(p.command, p.cwd) ? rendre(true) : dit.accord(m.id, p.reason || direCommande(p.command || '', p.cwd || ''), p.networkApprovalContext ? T('Access to {name}', { name: p.networkApprovalContext.host }) : sansShell(p.command || T('Command not given')) + (p.cwd && !chezShorty(p.cwd) ? `\n${T('From the folder {name}', { name: p.cwd })}` : ''), rendre);
        if (m.method === 'item/fileChange/requestApproval') return dit.accord(m.id, p.reason || T('Changes a file outside the work folders'), chemins.get(p.itemId) || p.grantRoot || '', rendre);
        return ecrire(s.cle, { id: m.id, error: { code: -32601, message: 'Non disponible dans Shorty' } });
      }
      if (m.method === 'serverRequest/resolved') return dit.range(p.requestId);
      if (m.method === 'item/agentMessage/delta') return dit.texte(p.itemId, p.delta);
      if (m.method === 'item/started' && fait[p.item.type]) { const [nom, detail] = fait[p.item.type](p.item); if (p.item.type === 'fileChange') chemins.set(p.item.id, detail); return dit.etape(p.item.id, nom, detail); }
      if (m.method === 'item/completed') { if (p.item.type === 'agentMessage') return dit.entier(p.item.id, p.item.text); if (fait[p.item.type]) dit.fini(p.item.id, !/failed|declined/.test(p.item.status || '')); return; }
      if (m.method === 'turn/completed') { tour = null; return dit.fin(p.turn.status === 'failed' ? p.turn.error?.message || T('The request failed') : ''); }
    }
  };
}

const clairSouci = (ia, t) => /log ?in|unauthori|authenticat|401/i.test(t) ? T('{ai} is not signed in on this PC. Open a terminal, run “{command}”, sign in, then send your request again.', { ai: NOMS_IA[ia], command: ia === 'claude' ? 'claude' : 'codex login' }) : /limit|quota/i.test(t) ? T('Your {ai} plan has reached its limit. Message received: {text}', { ai: NOMS_IA[ia], text: t }) : enClair(t);
window.IA = {
  occupe: cle => !!ias.get(cle)?.enCours,
  auTravail: () => [...ias.values()].some(s => s.enCours),
  /* Envoie un message. `dit` reçoit les nouvelles. La conversation reprend là où elle en était, même après une fermeture. */
  async envoyer({ cle, ia, session, texte, dit }) {
    let s = ias.get(cle);
    const finir = souci => { if (!s.enCours) return; s.enCours = false; clearTimeout(s.butoir); clearTimeout(s.repos); s.repos = setTimeout(() => IA.fermer(cle, false), 90000); dit.fin(souci ? clairSouci(ia, souci) : '', s.stoppe); s.stoppe = false; };
    try {
      if (!s) {
        s = { cle, reprise: session, tot: [], enCours: true, dit }; ias.set(cle, s);
        s.dit = { ...dit, fin: finir }; s.place = await lancer('ia_ouvrir', { cle, ia, reprise: session || null });
        s.voix = (ia === 'claude' ? parlerClaude : parlerChatgpt)(s); s.tot.splice(0).forEach(m => s.voix.recevoir(m));
      }
      clearTimeout(s.repos); s.enCours = true; s.dit = { ...dit, fin: finir }; await s.voix.envoyer(texte);
    } catch (e) { finir(String(e.message || e)); IA.fermer(cle, true); }
  },
  /* D'abord poliment. Si rien ne se passe en quatre secondes, le programme est arrêté, rendu compris. */
  arreter(cle) { const s = ias.get(cle); if (!s?.enCours) return; s.stoppe = true; s.voix?.arreter(); s.butoir = setTimeout(() => { if (s.enCours) { s.dit.fin(''); IA.fermer(cle, true); } }, 4000); },
  fermer(cle, net) { const s = ias.get(cle); if (!s) return; ias.delete(cle); clearTimeout(s.repos); lancer('ia_fermer', { cle, net }).catch(() => {}); }
};
window.__TAURI__.event.listen('ia', ({ payload: { cle, pid, message } }) => { const s = ias.get(cle); if (!s || (s.place && s.place.pid !== pid)) return; s.voix ? s.voix.recevoir(message) : s.tot.push(message); });
window.__TAURI__.event.listen('ia-fin', ({ payload: { cle, pid, erreur } }) => { const s = ias.get(cle); if (!s || s.place?.pid !== pid) return; ias.delete(cle); if (s.enCours) s.dit.fin(erreur.trim().split('\n').pop() || T('The program stopped without warning')); });

/* Ce que l'IA reçoit : la demande, puis chaque pièce avec son chemin. */
const lignes = l => l.map(j => `- ${j}`).join('\n');
/* La campagne ouverte à l'écran : son identifiant et où en est chaque clip, compte par compte. */
const ETATS_POST = { sending: 'envoi en cours', scheduled: 'programmé', published: 'posté', failed: 'raté', missing: 'introuvable dans Schedchie', cancelled: 'retiré de Schedchie' };
function direCampagne(c) {
  const post = p => `${p.private ? 'essai privé' : p.held ? 'en attente, sans heure' : ETATS_POST[p.state] || p.state} sur ${p.platform} ${p.account || p.account_id}${p.at && !p.held ? ` (${p.at})` : ''}`;
  const pauses = [c.paused && 'toute la campagne', ...Object.keys(c.paused_accounts || {})].filter(Boolean);
  return `Campagne ouverte dans l'application : « ${c.name} », ${c.id ? `identifiant ${c.id}` : 'sans profil de campagne'}.${pauses.length ? ` En pause : ${pauses.join(', ')}.` : ''}\nSes clips :\n${lignes(c.clips.map(x => `${x.file} « ${x.title} » : ${x.gone ? 'fichier disparu, ' : ''}${[x.posts.every(p => p.private || p.state === 'cancelled') && 'pas programmé', ...x.posts.map(post)].filter(Boolean).join(' ; ')}`))}`;
}
function rediger(demande, joints, campagne) {
  const clips = joints.filter(j => j.video && !j.source), sources = joints.filter(j => j.source), fichiers = joints.filter(j => j.chemin), choix = joints.filter(j => !j.video && !j.chemin);
  return [demande, campagne && direCampagne(campagne), clips.length && `Clips de Shorty à reprendre :\n${lignes(clips.map(j => `${j.video} (${j.montage ? 'montage gardé' : 'sans montage gardé'})`))}`, sources.length && `Vidéos sources :\n${lignes(sources.map(j => j.video))}`,
    fichiers.length && `Fichiers joints :\n${lignes(fichiers.map(j => j.chemin))}`, choix.length && `Choisi dans la bibliothèque de Shorty : ${choix.map(j => j.ref || j.nom).join(', ')}`].filter(Boolean).join('\n\n');
}
