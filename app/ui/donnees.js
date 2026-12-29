/* Les noms donnés à ce que Shorty possède : l'anglais, puis le français. Un nom absent d'ici s'affiche tel que Shorty l'écrit : rien n'est à ajouter pour voir une nouvelle ressource. */
const auChoix = l => Object.fromEntries(Object.entries(l).map(([nom, deux]) => [nom, deux[LANGUE === 'fr' ? 1 : 0]]).filter(([, t]) => t));
window.NOMS_CADRES = auChoix({ window_3x4: ['Tall 3:4', 'Vertical 3:4'], window_1x1: ['Square', 'Carré'], window_4x3: ['Old TV 4:3', 'Télé 4:3'], window_16x9: ['Full 16:9', '16:9 entier'], window_cinema: ['Cinema 2.39', 'Cinéma 2.39'], window_ultrawide: ['Thin strip', 'Bandeau'], window_stack2: ['Two pictures', 'Deux images'], window_stack3: ['Three heads', 'Trois têtes'], window_slices: ['Cut in three', 'Coupé en trois'], window_side: ['Side by side', 'Côte à côte'], window_circle: ['Fisheye', 'Œil de poisson'], window_film: ['Polaroid', 'Polaroid'], window_keyhole: ['Keyhole', 'Serrure'], window_arch: ['Arch', 'Arche'], window_binoculars: ['Binoculars', 'Jumelles'] });
window.NOMS_COULEURS = auChoix({ natural: ['Natural', 'Naturel'], warm: ['Warm', 'Chaud'], cinema: ['Cinema', 'Cinéma'] });
/* Les états de la page Campagnes : le nom du filtre, puis pour un clip et pour plusieurs. */
window.NOMS_ETAPES = auChoix({ todo: [['Not scheduled', 'not scheduled', 'not scheduled'], ['Pas programmés', 'pas programmé', 'pas programmés']], scheduled: [['Scheduled', 'scheduled', 'scheduled'], ['Programmés', 'programmé', 'programmés']], reserve: [['Waiting', 'waiting', 'waiting'], ['En attente', 'en attente', 'en attente']], posted: [['Posted', 'posted', 'posted'], ['Postés', 'posté', 'postés']], failed: [['Failed', 'failed', 'failed'], ['En échec', 'en échec', 'en échec']] });
window.NOMS_USAGES = auChoix({ Positif: ['Positive'], Educatif: ['Educational', 'Éducatif'], Emotion: ['Emotion', 'Émotion'], Defi: ['Challenge', 'Défi'], Autorite: ['Authority', 'Autorité'], Drole: ['Funny', 'Drôle'], Narration: ['Storytelling'], 'Recit triste': ['Sad story', 'Récit triste'], Boucle: ['Loops', 'Boucles'], Musique: ['Other', 'Autres'] });
/* Shorty décrit ses styles en français, dans leurs fichiers. En anglais, voici les mêmes descriptions, avec le nom quand il change. */
window.NOMS_STYLES = auChoix({ cinema: ['Cinema', 'Cinéma'], cotes: ['Sides', 'Côtés'], escalier: ['Stairs'], net: ['Clean'], pastille: ['Pill'], rebond: ['Bounce'] });
window.STYLES_DITS = auChoix({
  cinema: ['A calm sentence in thin letters. Each word fades in slowly out of a blur. Key words are in italics.'],
  duo: ['Two words at a time on one line, a long word stays alone. No effect. For a split screen, where the text should hide little of the picture.'],
  editorial: ['One word at a time, and the key word in giant capitals between two small lines. The end of a sentence inverts the picture.'],
  escalier: ['Ordinary words stay small, alone in the center. A sentence with a key word builds up in steps at the top, from blurred to sharp.'],
  impact: ['Key words and numbers hit in giant letters, alone on screen. The other words pass by, small, in the same place.'],
  kinetic: ['Two or three offset lines that fill up with the voice. Small words go in pairs, a long word stays alone. The key word is brushed in red, then orange.'],
  motion: ['A small lowercase lead-in, then the giant word that snaps in. One or two color cards with a huge “!” or “?”.'],
  net: ['Simple and clean: two words at a time, cream color, no animation. A key word is a little bigger.'],
  pastille: ['A short sentence. A colored background slides from word to word with the voice.'],
  rebond: ['A short sentence in capitals. The spoken word grows with a light bounce and changes color.'],
  spatial: ['Two lines, upright then cream italics, placed in an empty part of the picture. Words arrive one by one and the text moves with each sentence.']
});
/* Les types de la page Sons, reconnus à l'usage que Shorty donne à chaque son. Le premier qui convient l'emporte. */
window.RAYONS = [[T('Clicks and pops'), /click|pop,|keyboard/], [T('Transitions'), /transition|builds up|digital/], [T('Impacts'), /boom|door|tension|power goes/], [T('Money'), /money/], [T('Camera'), /camera/], [T('Ideas and jokes'), /idea|opens|joke/]];
