const P=RACINE+'assets/fonts/';
/* Famille, puis ses fichiers : [nom du style, fichier] */
window.POLICES=[
['Neue Haas Grotesk',[['Black','NeueHaasDisplayBlack.ttf'],['Bold','NeueHaasDisplayBold.ttf'],['Medium','NeueHaasDisplayMediu.ttf'],['Roman','NeueHaasDisplayRoman.ttf'],['Light','NeueHaasDisplayLight.ttf'],['Thin','NeueHaasDisplayThin.ttf'],['XXThin','NeueHaasDisplayXXThin.ttf'],['Black Italic','NeueHaasDisplayBlackItalic.ttf'],['Italic','NeueHaasDisplayRomanItalic.ttf']]],
['Druk Wide',[['Bold','DrukWideBold.ttf']]],
['Instrument Serif',[['Regular','InstrumentSerif-Regular.ttf'],['Italic','InstrumentSerif-Italic.ttf']]],
['Relationship of Melodrame',[['Regular','RelationshipOfMelodrame.ttf'],['Original','RelationshipOfMelodrame-Original.ttf']]],
['SF Pro Display',[['Black','SF-Pro-Display-Black.otf'],['Bold','SF-Pro-Display-Bold.otf'],['Bold Italic','SF-Pro-Display-BoldItalic.otf']]],
['Gropfy',[['Regular','gropfy.otf']]],
['Yellowtail',[['Regular','Yellowtail-Regular.ttf']]],
['Montserrat',[['Black','Montserrat-Black.ttf'],['ExtraBold','Montserrat-ExtraBold.ttf']]],
['Playfair Display',[['Regular','PlayfairDisplay.ttf']]],
['Advercase',[['Bold','Advercase-Bold.otf'],['Regular','Advercase-Regular.otf']]],
['Almoneda',[['Bold','Almoneda-Bold.otf'],['Regular','Almoneda-Regular.otf']]],
['Belgiano Serif',[['Regular','BelgianoSerif-Regular.ttf']]],
['Caveat',[['Bold','Caveat-Bold.ttf']]],
['Cormorant Garamond',[['Light','CormorantGaramond.ttf']]],
['Du Bellay',[['Regular','dubellay.ttf'],['Italic','dubellit.ttf']]],
['Stay Winter',[['Regular','stay_winter.otf']]],
['STIX Two Text',[['Bold','STIXTwoText-Bold.ttf'],['SemiBold','STIXTwoText-SemiBold.ttf'],['Medium','STIXTwoText-Medium.ttf'],['Regular','STIXTwoText-Regular.ttf'],['Italic','STIXTwoText-Italic.ttf'],['Bold Italic','STIXTwoText-BoldItalic.ttf']]],
['Times New Roman',[['Bold','timesbd.ttf'],['Regular','times.ttf'],['Italic','timesi.ttf'],['Bold Italic','timesbi.ttf']]],
['Inter',[['Bold','Inter-Bold.ttf']]],['Roboto',[['Black','Roboto-Black.ttf'],['Bold','Roboto-Bold.ttf']]],
['Google Sans',[['Bold','GoogleSans-Bold.ttf']]],['Helvetica',[['Bold','Helvetica-Bold.ttf']]]];
window.nomPolice=f=>'p_'+f.replace(/\W/g,'_');
document.head.append(Object.assign(document.createElement('style'),{textContent:POLICES.flatMap(([,l])=>l).map(([,f])=>`@font-face{font-family:${nomPolice(f)};src:url("${P}${f}");font-display:block}`).join('')}));

window.CADRE_NOMS={window_3x4:'Vertical 3:4',window_1x1:'Carré',window_4x3:'Télé 4:3',window_16x9:'16:9 entier',window_cinema:'Cinéma 2.39',window_ultrawide:'Bandeau',window_stack2:'Deux images',window_stack3:'Trois têtes',window_slices:'Coupé en trois',window_side:'Côte à côte',window_circle:'Œil de poisson',window_film:'Polaroid',window_keyhole:'Serrure',window_arch:'Arche',window_binoculars:'Jumelles'};
window.FILS=[
{nom:'GTA 6 sans crime',clips:['caylus1','caylus2','caylus3'],demande:'Trois clips de cette vidéo pour la campagne Good Kernel. Jeu en haut, webcam en bas.',source:'caylus_cant_break_laws.mp4',fin:'Tes trois clips sont prêts, avec la marque Good Kernel et la légende à poster.'},
{nom:'Road House 2',clips:['road1','road2','roadb2'],demande:'Fais des clips courts de la bande-annonce, fond flou.',source:'RDH2_2027_Teaser_Full_Dalton.mp4',fin:'Trois clips tirés de la bande-annonce. Le plus court fait 14 secondes.'},
{nom:'Wavelength avec Grayson',clips:['mya2','mya3','mya5'],demande:'Trouve les moments les plus drôles de la partie, sous-titres animés.',source:'WAVELENGTH_ft._GRAYSON_HUNTER.mp4',fin:'Trois moments retenus. Celui du poil de nez est le plus fort.'},
{nom:'Kevin Jonas, Hey Girls',clips:['hey1','hey2','hey3'],demande:'Trois extraits du podcast, cadre entier, sous-titres simples.',source:'KEVIN JONAS V8_FINAL.mp4',fin:'Trois extraits prêts, la légende Hey Girls est déjà écrite.'}];
