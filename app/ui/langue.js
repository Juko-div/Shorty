/* Les réglages gardés et la langue. Le code parle anglais, ce fichier donne le français.
   T('{n} more', { n: 3 }) remplit les trous. Un texte absent d'ici reste en anglais : tests/test_app_chat.py le signale. */
const reglages = (() => { try { return JSON.parse(localStorage.shorty || '{}'); } catch { return {}; } })();
/* Au départ : anglais, sombre, sans animation. Un réglage d'avant le choix de la langue est remis à ces valeurs, une seule fois. */
if (!reglages.langue) { Object.assign(reglages, { langue: 'en', theme: 'sombre' }); delete reglages.calme; try { localStorage.shorty = JSON.stringify(reglages); } catch {} }
window.LANGUE = reglages.langue === 'fr' ? 'fr' : 'en';

window.FRANCAIS = {
  /* Fenêtre et menu */
  'Menu': 'Menu', 'Menu (Ctrl B)': 'Menu (Ctrl B)', 'Minimize': 'Réduire', 'Maximize': 'Agrandir', 'Close': 'Fermer', 'Navigation': 'Navigation',
  'New edit': 'Nouveau montage', 'Clips': 'Sorties', 'Library': 'Ressources', 'Edits': 'Montages', 'Source videos': 'Vidéos sources', 'Captions': 'Sous-titres', 'Fonts': 'Polices', 'Colors': 'Couleurs', 'Frames': 'Cadres', 'Sounds': 'Sons', 'Music': 'Musique',
  '{n} more': '{n} de plus', 'Dark': 'Sombre', 'Light': 'Clair', 'Switch to light': 'Passer en clair', 'Switch to dark': 'Passer en sombre', 'Settings': 'Réglages',
  /* Réglages */
  'Language': 'Langue', 'Animations': 'Animations', 'Off': 'Non', 'On': 'Oui', 'Off is lighter for this PC.': 'Sans animation, l’app est plus légère pour ce PC.', 'An edit is running. Change this once it is done.': 'Un montage est en cours. Change ce réglage quand il sera fini.',
  'Notification sound': 'Son des notifications', 'A sound when a link is ready, another when a post fails.': 'Un son quand un lien arrive, un autre quand un post échoue.', 'Hear the link': 'Écouter le lien', 'Hear the failure': 'Écouter l’échec',
  /* Accueil et boîte */
  'Home': 'Accueil', 'What are we editing?': 'On monte quoi\u00a0?', 'Message': 'Message', 'Attach a video': 'Joindre une vidéo', 'AI': 'IA', 'Send': 'Envoyer', 'Stop': 'Arrêter', 'Start a new edit instead': 'Plutôt un nouveau montage',
  'Drop a video, paste a link or describe the edit': 'Dépose une vidéo, colle un lien ou décris le montage', 'Ask Shorty': 'Demander à Shorty', 'Reply': 'Répondre', 'In “{name}”': 'Dans « {name} »',
  'What should change in these clips?': 'Que changer sur ces clips ?', 'What should change in this clip?': 'Que changer sur ce clip ?', 'What should we do with these videos?': 'Que faire de ces vidéos ?', 'What should we do with this video?': 'Que faire de cette vidéo ?',
  'Version {n}': 'Version {n}', 'Original': 'Original', 'Already in the box': 'Déjà dans la boîte', 'Remove {name}': 'Retirer {name}', 'Attach a video or a brief': 'Joindre une vidéo ou un brief', 'Videos and documents': 'Vidéos et documents',
  /* Clips et sources */
  'Rendered clips': 'Clips rendus', 'All clips': 'Tous les clips', 'Tests': 'Essais', 'Videos': 'Vidéos', 'All': 'Tout', 'Other': 'Autres', 'Add': 'Ajouter', 'Add {name} to the chat': 'Ajouter {name} au chat', 'Not readable yet': 'Pas encore lisible', 'Folder': 'Dossier',
  'No clips here yet. The next one Shorty renders will show up on its own.': 'Aucun clip ici pour le moment. Le prochain rendu de Shorty apparaîtra tout seul.',
  'No videos yet. Add one, or drop it here. The ones Shorty downloads show up too.': 'Aucune vidéo pour le moment. Ajoutes-en une, ou glisse-la ici. Celles que Shorty télécharge apparaissent aussi.',
  /* Ajouter ses fichiers */
  'Add videos': 'Ajouter des vidéos', 'Add sounds': 'Ajouter des sons', 'Add music': 'Ajouter des musiques', 'Adding, {n}%': 'Ajout, {n} %', 'Added: {name}': 'Ajouté : {name}', '{n} files added': '{n} fichiers ajoutés', 'Already in Shorty: {name}': 'Déjà dans Shorty : {name}', 'Files are already being added': 'Un ajout est déjà en cours',
  '{n} files not added. {text}': '{n} fichiers non ajoutés. {text}', '{name} is not a video Shorty can read': 'Shorty ne peut pas lire {name} comme une vidéo', '{name} is not a sound Shorty can read': 'Shorty ne peut pas lire {name} comme un son', '{name} is longer than 30 seconds, add it to Music': '{name} dure plus de 30 secondes, ajoute-le dans Musique',
  'Not enough space on the disk for {name}': 'Pas assez de place sur le disque pour {name}', '{name} could not be copied': 'Impossible de copier {name}',
  '{n} new clips': '{n} nouveaux clips', 'New version: {name}': 'Nouvelle version : {name}', 'New clip: {name}': 'Nouveau clip : {name}', '{n} new source videos': '{n} nouvelles vidéos sources', 'New source video: {name}': 'Nouvelle vidéo source : {name}',
  /* Lecture */
  'Clip player': 'Lecture du clip', 'Campaign': 'Campagne', 'Length': 'Durée', 'Changes': 'Retouche', 'Rendered on': 'Rendu le', 'Added on': 'Ajoutée le', 'Picture': 'Image', 'File': 'Fichier', 'Versions': 'Versions', 'Unknown': 'Inconnue',
  'Quick, the edit is saved': 'Rapide, montage gardé', 'No saved edit, needs a full redo': 'Montage absent, à refaire', 'Add to chat': 'Ajouter au chat', 'Copy caption': 'Copier la légende', 'Open folder': 'Ouvrir le dossier', 'Previous clip': 'Clip précédent', 'Next clip': 'Clip suivant',
  'Caption copied': 'Légende copiée', 'Could not copy the caption': 'La légende n’a pas pu être copiée', 'This video does not play here, but Shorty can still edit it': 'Cette vidéo ne se lit pas ici, Shorty peut quand même la monter', '{a} of {b}': '{a} sur {b}',
  /* Campagnes */
  'Campaigns': 'Campagnes', 'All campaigns': 'Toutes les campagnes', 'Failed': 'En échec', 'Going out': 'Mise en ligne', 'Being checked': 'À vérifier', 'Private trial': 'Essai privé',
  'Link on its way': 'Le lien arrive', 'TikTok gives no link': 'TikTok ne donne pas le lien', 'Not found in Schedchie': 'Introuvable dans Schedchie', 'Posted without Shorty': 'Posté sans Shorty',
  'Copy link': 'Copier le lien', 'Link copied': 'Lien copié', 'Could not copy the link': 'Le lien n’a pas pu être copié', 'Copy all links ({n})': 'Copier tous les liens ({n})', '{n} links copied': '{n} liens copiés', 'Play {name}': 'Lire {name}',
  'The video file is gone': 'Le fichier vidéo n’est plus là', 'No campaign yet. It shows up here with its first clips.': 'Aucune campagne pour le moment. Elle apparaît ici avec ses premiers clips.', 'Shorty cannot read the posts of this campaign. Ask it to repair the registry.': 'Shorty ne peut pas lire les posts de cette campagne. Demande-lui de réparer le registre.',
  '{n} clip': '{n} clip', '{n} clips': '{n} clips', '{n}% of the clips': '{n} % des clips', 'next one: {hour}': 'prochain départ : {hour}', 'ready, you choose when they leave': 'prêts, tu choisis quand ils partent', 'nothing planned for them': 'aucun départ prévu',
  /* Les posts d'une campagne */
  'Account': 'Compte', 'All accounts ({n})': 'Tous les comptes ({n})', 'All of {name} ({n})': 'Tout {name} ({n})', 'Search an account': 'Chercher un compte', 'Today': 'Aujourd’hui', 'Tomorrow': 'Demain',
  'Pause the campaign': 'Mettre la campagne en pause', 'Resume the campaign': 'Reprendre la campagne', 'Paused on this account': 'Ce compte est en pause', 'This account goes on': 'Ce compte reprend', 'Second try': 'Deuxième essai',
  'A video came out on this account at that hour. Look before you publish again.': 'Une vidéo est sortie sur ce compte à cette heure. Regarde avant de republier.',
  '1 view': '1 vue', '{n} views': '{n} vues', 'No views': '0 vue', 'Read at {hour}': 'Relevé : {hour}', 'Schedchie did not answer. {text}': 'Schedchie n’a pas répondu. {text}', 'Total of this campaign on this account': 'Total de cette campagne sur ce compte',
  'Pause': 'Mettre en pause', 'Resume': 'Reprendre', 'Paused': 'En pause', 'Paused since {hour}': 'En pause depuis le {hour}', 'Nothing leaves before you resume.': 'Rien ne part avant que tu reprennes.', 'Paused, nothing leaves any more': 'En pause, plus rien ne part', 'The campaign goes on': 'La campagne reprend', 'This campaign or this account is paused': 'Cette campagne ou ce compte est en pause',
  'Here are the new hours. Nothing has moved yet.': 'Voici les nouvelles heures. Rien n’a encore bougé.', 'Resume with these hours': 'Reprendre à ces heures', 'Stay paused': 'Rester en pause', 'Those hours were too close, here are new ones': 'Ces heures étaient trop proches, en voici de nouvelles',
  '{n} posts still have their hour. Shorty tries again by itself.': '{n} posts ont encore leur heure. Shorty réessaie tout seul.', '1 post still has its hour. Shorty tries again by itself.': '1 post a encore son heure. Shorty réessaie tout seul.', 'Try now': 'Réessayer maintenant',
  'To check': 'À vérifier', 'Scheduled': 'Programmés', 'Waiting': 'En attente', 'Posted': 'Postés', 'Not scheduled': 'Pas programmés', 'No hour': 'Sans heure', 'Remove the hour': 'Retirer l’heure',
  'Publish': 'Publier', 'Publish now': 'Publier maintenant', 'Schedule this campaign…': 'Programmer cette campagne…', 'When {name} leaves': 'Départ de {name}', 'Minutes': 'Minutes', 'Half an hour earlier': 'Une demi-heure plus tôt', 'Half an hour later': 'Une demi-heure plus tard', 'Earlier weeks': 'Semaines précédentes', 'Later weeks': 'Semaines suivantes', 'Already that day: {hours}': 'Déjà ce jour-là : {hours}', 'Nothing else that day on this account': 'Rien d’autre ce jour-là sur ce compte', 'Publish again': 'Republier', 'Change': 'Modifier', 'Schedule': 'Programmer', 'Put on hold': 'Mettre en attente', 'Hour': 'Heure', 'One moment…': 'Un instant…', 'In {time}': 'Dans {time}', 'The link follows': 'Le lien suivra',
  'Tomorrow, {hour}': 'Demain, {hour}', 'Just now': 'À l’instant', '{n} min ago': 'il y a {n} min', '{n} h ago': 'il y a {n} h', 'Leaves: {hour}': 'Départ : {hour}', 'Waiting, it leaves when you say so': 'En attente, il partira quand tu le diras',
  'Canceled, the post is waiting': 'Annulé, le post est en attente', 'Canceled, the post keeps its former hour': 'Annulé, le post garde son heure d’avant',
  'By hand': 'À la main', 'Every hour': 'Toutes les heures', 'Every {n} hours': 'Toutes les {n} h', 'Every {n} minutes': 'Toutes les {n} min', 'Rhythm of {name}': 'Rythme de {name}', 'Rhythm changed': 'Rythme changé', 'Apply': 'Appliquer', 'Keep as it was': 'Ne rien changer',
  '{rhythm}: here are the new hours. Nothing has moved yet.': '{rhythm} : voici les nouvelles heures. Rien n’a encore bougé.', '{n} posts lose their hour. Each one leaves when you say so.': 'Posts mis en attente : {n}. Chacun partira quand tu le diras.',
  'This clip already has another post on this account': 'Ce clip a déjà un autre post sur ce compte', 'Schedchie has not confirmed yet': 'Schedchie n’a pas encore confirmé',
  'This post is already leaving or online': 'Ce post est déjà en train de partir, ou en ligne', 'This post is no longer in Schedchie': 'Ce post n’est plus dans Schedchie', 'Choose an hour at least 3 minutes away': 'Choisis une heure dans 3 minutes ou plus', 'Another change is under way, try again': 'Un autre changement est en cours, réessaie',
  'Schedchie did not confirm the change. {text}': 'Schedchie n’a pas confirmé le changement. {text}', 'Not changed. {text}': 'Rien n’a changé. {text}',
  /* Bibliothèque */
  'Shorty is preparing the previews…': 'Shorty prépare les aperçus…', 'Shorty is preparing the colors…': 'Shorty prépare les couleurs…', 'Preview text': 'Texte des aperçus', 'Key word': 'Mot fort', 'Background picture': 'Image de fond', 'Use': 'Utiliser', 'Use {name}': 'Utiliser {name}', 'Listen to {name}': 'Écouter {name}',
  'Nobody knew he was about to lose everything': 'Personne ne savait qu’il allait tout perdre', 'Write a sentence': 'Écris une phrase', 'Picture {n}': 'Image {n}', '{name} captions': 'Sous-titres {name}', '{name} frame': 'Cadre {name}', '{name} at {n}%': '{name} à {n} %',
  'Original picture': 'Image d’origine', 'Picture with the color table': 'Image avec la table de couleurs', 'Before': 'Avant', 'After': 'Après', 'Strength': 'Intensité', 'Test picture': 'Image de test', 'Shorty cannot read this table': 'Shorty ne peut pas lire cette table',
  'Sound type': 'Type de son', 'Mood': 'Usage', 'Search a title': 'Chercher un titre', 'The moment that lands on the word': 'L’instant qui tombe sur le mot', 'File not found': 'Fichier introuvable',
  'Clicks and pops': 'Clics et pops', 'Transitions': 'Transitions', 'Impacts': 'Impacts', 'Money': 'Argent', 'Camera': 'Photo', 'Ideas and jokes': 'Idée et humour',
  /* Conversation */
  'Edit': 'Montage', 'Delete': 'Supprimer', 'Delete the chat {name}': 'Supprimer la conversation {name}', 'Chat deleted, the clips stay': 'Conversation supprimée, les clips restent', 'Undo': 'Annuler', '{ai} needs your OK': '{ai} demande ton accord', 'Allow': 'Autoriser', 'Decline': 'Refuser',
  '{n} steps': '{n} étapes', 'Still working': 'Continue', '{ai} is starting': '{ai} démarre', 'Preview': 'Aperçu', 'Stopped.': 'Arrêté.', '{name}: answer ready': '{name} : réponse prête', 'Say what you want to change': 'Dis ce que tu veux changer', 'A message is already waiting': 'Un message attend déjà',
  'Turn this into clips.': 'Fais-en des clips.', 'Keep these choices for the edit.': 'Garde ces choix pour le montage.',
  /* Étapes de l'IA */
  'Makes the clips': 'Fabrique les clips', 'Reads the campaign': 'Lit la campagne', 'Looks at the clip': 'Regarde le clip', 'Prepares a preview': 'Prépare un aperçu', 'Fixes the clip': 'Corrige le clip', 'Looks for the videos': 'Cherche les vidéos', 'Downloads the video': 'Télécharge la vidéo', 'Transcribes the video': 'Transcrit la vidéo',
  'Checks the calendar': 'Contrôle le calendrier', 'From the folder {name}': 'Depuis le dossier {name}', 'Schedules the posts of this calendar': 'Programme les posts de ce calendrier', 'Reads the links of the posts': 'Relève les liens des posts',
  'Prepares the choice of moments': 'Prépare le choix des extraits', 'Checks the clips': 'Vérifie les clips', 'Looks at the pictures': 'Regarde les images', 'Writes the caption': 'Écrit la légende', 'Looks through the styles': 'Consulte les styles', 'Cleans temporary files': 'Nettoie les fichiers temporaires', 'Uses Shorty': 'Utilise Shorty', 'Runs a command': 'Lance une commande',
  'Reads {name}': 'Lit {name}', 'Writes {name}': 'Écrit {name}', 'Changes {name}': 'Modifie {name}', 'Looks at {name}': 'Regarde {name}', 'Uses {name}': 'Utilise {name}', 'a file': 'un fichier', 'Looks for a file': 'Cherche un fichier', 'Searches the files': 'Cherche dans les fichiers', 'Reads a web page': 'Lit une page web', 'Searches the web': 'Cherche sur le web', 'Hands over part of the work': 'Confie une partie du travail', 'Opens a guide': 'Ouvre un guide',
  'Access to {name}': 'Accès à {name}', 'Command not given': 'Commande non communiquée', 'Changes a file outside the work folders': 'Modifie un fichier hors des dossiers de travail',
  /* Problèmes */
  'Shorty cannot find its files': 'Shorty ne trouve pas ses fichiers', '{problem}. Folder read: {folder}': '{problem}. Dossier lu : {folder}', '{name} not found': '{name} introuvable', 'The request failed': 'La demande a échoué', 'The program stopped without warning': 'Le programme s’est arrêté sans prévenir',
  '{ai} is not signed in on this PC. Open a terminal, run “{command}”, sign in, then send your request again.': '{ai} n’est pas connecté sur ce PC. Ouvre un terminal, lance « {command} », connecte-toi, puis renvoie ta demande.',
  'Your {ai} plan has reached its limit. Message received: {text}': 'La limite de ton abonnement {ai} est atteinte. Message reçu : {text}',
  /* Ceux que l'application Rust renvoie */
  'Unknown AI': 'IA inconnue', 'Unreadable conversation': 'Conversation illisible', '{ai} is not installed on this PC': '{ai} n’est pas installé sur ce PC', '{ai} does not start: {text}': '{ai} ne démarre pas : {text}', 'The conversation is closed': 'La conversation est fermée', 'The AI has stopped': 'L’IA s’est arrêtée',
  'This file is gone': 'Ce fichier n’est plus là', 'This file is not a Shorty video': 'Ce fichier n’est pas une vidéo de Shorty', 'The Python engine does not start: {text}': 'Le moteur Python ne démarre pas : {text}', 'The Python engine has stopped': 'Le moteur Python s’est arrêté', 'Unreadable answer from the engine: {text}': 'Réponse illisible du moteur : {text}'
};
const remplir_trous = (t, v = {}) => t.replace(/\{(\w+)\}/g, (tout, nom) => nom in v ? v[nom] : tout);
window.T = (texte, valeurs) => remplir_trous(LANGUE === 'fr' ? FRANCAIS[texte] ?? texte : texte, valeurs);
/* Un problème arrive déjà rempli : on retrouve sa phrase pour la dire dans la bonne langue. */
window.enClair = probleme => {
  const t = String(probleme?.message ?? probleme); if (LANGUE !== 'fr') return t; if (FRANCAIS[t]) return FRANCAIS[t];
  for (const modele of Object.keys(FRANCAIS).filter(m => /^(The Python|Unreadable answer|\{ai\} (is not installed|does not start))/.test(m)).sort((a, b) => b.length - a.length)) { // Le plus précis d'abord.
    const noms = [], r = new RegExp('^' + modele.replace(/[.*+?^$()|[\]\\]/g, '\\$&').replace(/\{(\w+)\}/g, (x, n) => { noms.push(n); return '([^]+?)'; }) + '$'), m = t.match(r); if (m) return T(modele, Object.fromEntries(noms.map((n, i) => [n, m[i + 1]])));
  }
  return t;
};
window.virgule = nombre => LANGUE === 'fr' ? String(nombre).replace('.', ',') : String(nombre);
/* La page est écrite en anglais. En français, chaque texte et chaque nom lu à voix haute est remplacé avant que la fenêtre se montre. */
window.traduirePage = () => {
  const r = document.documentElement; r.lang = LANGUE; for (const [nom, t] of [['--prepare', 'Shorty is preparing the previews…'], ['--prepare-couleurs', 'Shorty is preparing the colors…']]) r.style.setProperty(nom, JSON.stringify(T(t)));
  if (LANGUE === 'en') return; const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT), l = []; while (w.nextNode()) l.push(w.currentNode);
  l.forEach(n => { const t = n.data.trim(); if (t && FRANCAIS[t]) n.data = n.data.replace(t, () => FRANCAIS[t]); });
  document.querySelectorAll('[aria-label],[title],[placeholder],[alt]').forEach(e => ['aria-label', 'title', 'placeholder', 'alt'].forEach(a => { const t = e.getAttribute(a); if (t && FRANCAIS[t]) e.setAttribute(a, FRANCAIS[t]); }));
};
