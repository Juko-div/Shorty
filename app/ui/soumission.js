/* La soumission automatique d'une campagne sur Content Rewards : le compte se connecte une fois, puis chaque campagne s'allume ou s'éteint ici. */
let soumissionVue = false, connexion = false, choixCR = null, visee = null; // Le panneau, une connexion en cours, et les campagnes proposées pour `choixCR.id`.
const etatCR = c => { const r = c.rewards || {}; return !r.on && r.stopped ? 'arret' : !r.on ? 'non' : r.account.connected ? 'oui' : 'perdue'; };

/* Lance ce qui parle à Content Rewards et attend sa réponse. Rend le résultat, ou rien après avoir dit pourquoi. */
async function demanderCR(demande) {
  let r; try { const number = await moteur(demande); while (!(r = await moteur({ demande: 'steered', number })).over) await new Promise(ok => setTimeout(ok, 400)); } catch (e) { r = { error: enClair(e) }; }
  if (r.error) { annonce(r.error); return null; } return r.result;
}
async function connecterCR(c) {
  if (connexion) return; connexion = true; poserCampagnes(); const r = await demanderCR({ demande: 'rewards_connect' }); connexion = false; choixCR = null; await lireCampagnes(); poserCampagnes();
  if (r?.connected) { annonce(T('Content Rewards is connected')); window.__TAURI__.event.emit('publications'); } // Un post attend peut-être déjà.
}
async function deconnecterCR() {
  const sur = await demanderCR({ demande: 'rewards_disconnect' }); choixCR = null; await lireCampagnes(); poserCampagnes();
  if (sur !== null) annonce(T(sur ? 'Content Rewards is disconnected' : 'Shorty forgot the account, but Content Rewards did not confirm. Cut the access there too: Settings, Profile, Connected apps.'));
}
async function proposerCR(c) {
  if (choixCR?.id === c.id) return; const moi = choixCR = { id: c.id, liste: null }; visee = null; const l = await demanderCR({ demande: 'rewards_choices', campaign: c.id });
  if (choixCR !== moi) return; choixCR.liste = l || []; choixCR.rate = !l; visee = l?.find(x => x.likely)?.id || null; poserCampagnes();
}
async function allumerCR(c) {
  const lieu = visee; if (!lieu || choixCR.agit) return; choixCR.agit = true; poserCampagnes(); const r = await demanderCR({ demande: 'rewards_on', campaign: c.id, target: lieu });
  choixCR = null; if (r) { soumissionVue = false; annonce(T('Links will be submitted automatically')); } await lireCampagnes(); poserCampagnes();
}
async function eteindreCR(c) { try { await moteur({ demande: 'rewards_off', campaign: c.id }); } catch (e) { return annonce(enClair(e)); } annonce(T('Links are no longer submitted')); await lireCampagnes(); poserCampagnes(); }

/* Le bouton en haut de la page dit l'état, et ouvre le panneau. */
function poserSoumission(c) {
  const b = $('#campagnes-soumission'); b.hidden = !c?.id; if (b.hidden) return; const e = etatCR(c);
  b.innerHTML = `<span class="etat" data-ton="${{ oui: 'posted', non: 'todo' }[e] || 'failed'}">${net(T({ oui: 'Automatic submission', non: 'Automatic submission off', arret: 'Submission stopped', perdue: 'Connect Content Rewards again' }[e]))}</span>`;
  b.setAttribute('aria-expanded', soumissionVue); b.onclick = () => { soumissionVue = !soumissionVue; poserCampagnes(); };
}
function panneauSoumission(c) {
  const s = el('div', 'propose soumettre'), r = c.rewards, compte = r.account, g = el('div'), dire = (t, cls = '') => s.append(el('p', cls, net(t)));
  s.dataset.cle = 'soumission'; s.append(el('p', '', `<b>${net(T('Submission on Content Rewards'))}</b>`));
  if (r.stopped) dire(T('Content Rewards refused posts here, so Shorty stopped. {text}', { text: r.stopped.reason || '' }), 'raison-k');
  if (!compte.connected) {
    dire(T(compte.lost ? 'The connection is over. Sign in again, your campaigns keep their settings.' : 'Sign in once, for all your campaigns. Shorty keeps an encrypted permission on this PC, never your password. Content Rewards asks to renew it every 90 days.'));
    const b = geste(T('Connect Content Rewards'), () => connecterCR(c), 'plein'); b.disabled = connexion; g.append(b); if (connexion) dire(T('Finish on the page that opened in your browser. Choose “Read and write”.'), 'agite');
  } else if (r.on) {
    dire(T('Each clip that Shorty posts in this campaign is submitted to {name} as soon as its link is there. Platforms taken: {list}.', { name: r.name, list: (r.platforms || []).map(p => RESEAUX[p] || p).join(', ') }));
    dire(T('The PC must be on and online. Plugged in, Shorty keeps it awake when a post leaves within 12 hours. Closing the lid can still put it to sleep.'), 'doux-k');
    g.append(geste(T('Turn off for this campaign'), () => eteindreCR(c)));
  } else {
    proposerCR(c); const l = choixCR.liste;
    if (!l) dire(T('Reading your campaigns…'), 'agite');
    else if (!l.length) { dire(T(choixCR.rate ? 'Content Rewards did not answer.' : 'No open campaign in your Content Rewards list. Join it there first.')); g.append(geste(T('Try again'), () => { choixCR = null; poserCampagnes(); })); }
    else {
      const groupe = T('Your open campaigns'), m = menuChoix('campagne cr', groupe, [{ valeur: null, nom: T('Choose the campaign') }, ...l.map(x => ({ valeur: x.id, nom: x.name, groupe, note: x.platforms.map(p => RESEAUX[p] || p).join(', ') }))], visee, v => { visee = v; poserCampagnes(); });
      dire(T('Where do the links of this campaign go?')); s.append(m); dire(T('Turning it on means that you have read the requirements of this campaign, and that you agree to submit every clip that Shorty posts in it.'), 'doux-k');
      const b = geste(T('Turn on for this campaign'), () => allumerCR(c), 'plein'); b.disabled = !visee || !!choixCR.agit; g.append(b);
    }
  }
  if (compte.connected) { const fin = el('span', 'fin-cr', net(T('Account connected until {date}', { date: dateDe(new Date(compte.until), false) }))); g.append(geste(T('Disconnect the account'), deconnecterCR), fin); }
  s.append(g); return s;
}
/* Sous un clip en ligne : ce que Content Rewards en a fait. */
const DIT_SOUMIS = { waiting: 'Being submitted', sending: 'Content Rewards did not confirm', submitted: 'Submitted, being reviewed', approved: 'Approved on Content Rewards', rejected: 'Rejected on Content Rewards', refused: 'Submission refused', missed: 'Not submitted in time' };
function ligneSoumise(p) {
  const { state, reason, code } = p.submission, rate = ['rejected', 'refused', 'missed'].includes(state), e = el('p', `soumis ${rate ? 'raison-k' : ''}`, net(T(DIT_SOUMIS[state] || state) + (rate && reason ? ` : ${reason}` : '')));
  e.title = code === 'no_answer' ? T('Content Rewards never answered. Look at your Submissions page before you submit it by hand.') : reason || ''; return e;
}
