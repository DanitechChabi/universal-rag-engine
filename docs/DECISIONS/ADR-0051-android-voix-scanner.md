# ADR-0051 — Application Android : conversation vocale hors ligne et scanner intelligent

- Statut : **acceptée** (9 décembre 2026, choix du porteur du projet : « dictée vocale hors ligne »,
  « scanner intelligent », « surtout, la discussion avec l'IA »)
- Références : ADR-0050 (application Android), ADR-0036 (conversation vocale), ADR-0048 (scanner web),
  ADR-0035 (API externes)

## Contexte

L'application Android (ADR-0050) affiche l'interface web du serveur. Deux usages souffrent sur
téléphone :

- **La conversation avec l'IA.** La voix passe par l'API de transcription du serveur, et donc par
  un service en ligne quand il est autorisé. Cela consomme des données, ne marche pas sur un
  réseau faible et dépend d'un réglage de l'administrateur. De plus, le navigateur intégré
  d'Android ne propose **pas** la synthèse vocale du web (`speechSynthesis`) : dans l'application,
  les réponses ne pouvaient pas être lues à voix haute.
- **Le scanner.** Le scanner web assemble des photos brutes : le fond de table et la perspective
  restent sur la page, et le texte n'est reconnu qu'une fois sur le serveur.

## Décision

### 1. Conversation vocale native

- **Reconnaissance de la parole sur le téléphone** avec Vosk (Kaldi, licence Apache 2.0) et le
  modèle `vosk-model-small-fr-0.22` (Apache 2.0, 41 Mo). Le son ne quitte jamais le téléphone et
  n'est jamais enregistré. Ça fonctionne sans réseau et sans réglage de l'administrateur.
- Le micro est lu par `AudioRecord` (source `VOICE_RECOGNITION`, 16 kHz). Le texte reconnu
  s'affiche **pendant** qu'on parle. La fin de phrase est détectée par Vosk : 1,2 s de silence,
  8 s d'attente au plus, 60 s de parole au plus. Le niveau sonore anime l'onde.
- **Lecture des réponses** par la synthèse vocale d'Android (`TextToSpeech`), en français, avec
  la voix installée sur le téléphone, hors ligne en général.
- Le modèle est copié une fois, à la première écoute, dans le dossier privé de l'application.
  Cela prend quelques secondes, et l'écran l'indique.
- Le web garde sa boucle mains libres (ADR-0036). Dans l'application, il utilise le moteur natif
  par le pont `RagoriaAndroid`. La question part ensuite au serveur comme une question écrite.
  Les réponses viennent toujours des documents, donc du serveur.

### 2. Scanner intelligent

Une activité native `ScanActivity` :

1. **Prise de vue** par l'application Appareil photo, sans permission CAMERA (comme dans
   ADR-0050), ou choix dans la galerie.
2. **Détection de la feuille**, écrite en Java pur, sans OpenCV : image réduite, seuil d'Otsu, plus
   grande zone claire, puis ses quatre coins. Les coins proposés **se déplacent au doigt**. Si la
   détection échoue, toute la photo est gardée.
3. **Redressement** de la perspective par `Matrix.setPolyToPoly` (inclus dans Android).
4. **Rendu** au choix :
   - « Document » : fond blanchi et ombres effacées, par division par le fond estimé ;
   - « Couleur » ;
   - « Noir et blanc ».
5. Plusieurs pages (40 au plus), avec suppression et reprise d'une page.
6. **Reconnaissance du texte sur le téléphone** avec Tesseract (Apache 2.0, via Tesseract4Android,
   Apache 2.0) et les données `tessdata_best` français et anglais (Apache 2.0). Le résultat est un
   **PDF dont le texte est sélectionnable**, avec une couche de texte invisible sous l'image. Il
   est cherchable dès son dépôt. Le serveur reste libre de refaire l'OCR.
7. Le PDF est remis à l'interface web par l'adresse interne `/__android/scan/<n>`, sur le modèle
   du partage d'ADR-0050. Il est ensuite déposé dans « Mes documents », comme le scanner web.

### 3. Construction et distribution

- Les dépendances sont **épinglées** dans `apps/android/deps.txt` (adresse et SHA-256). Elles sont
  téléchargées et vérifiées à chaque construction, et jamais copiées dans Git :
  - Vosk Android 0.3.75 et JNA 5.18.1 (Apache 2.0, choisie parmi ses deux licences) ;
  - Tesseract4Android 4.8.0 ;
  - le modèle français ;
  - les données Tesseract.

  Une empreinte qui ne correspond pas arrête la construction.
- Bibliothèques natives : `arm64-v8a` et `armeabi-v7a`. Le 32 bits est gardé pour les téléphones
  Android Go, nombreux dans nos pays. Les processeurs x86 ne sont pas couverts.
- L'APK pèse environ 70 Mo. Il n'entre plus dans Git (la limite de GitHub est de 100 Mo, et une
  alerte apparaît dès 50 Mo) : il est servi depuis le stockage public de fichiers du site (Vercel
  Blob), par la variable `RAGORIA_ANDROID_URL`, comme l'installateur Windows.

## Alternatives écartées

- **Whisper sur le téléphone** (whisper.cpp) : meilleure qualité, mais 75 Mo pour le plus petit
  modèle, et plusieurs secondes de calcul après chaque phrase sur un téléphone modeste. Vosk
  reconnaît pendant qu'on parle. À reconsidérer pour les téléphones puissants.
- **Reconnaissance vocale de Google** (`SpeechRecognizer`) : le son part chez Google sur la
  plupart des téléphones, et elle est absente de certains. C'est contraire à ADR-0035.
- **OpenCV** pour détecter la feuille : plus de 10 Mo par architecture pour une détection simple
  qu'un code de 200 lignes fait suffisamment bien, avec des coins ajustables.
- **ML Kit** (Google) : service propriétaire, et il dépend des services Google Play.

## Conséquences

- La conversation vocale fonctionne dans l'application même si l'administrateur n'a pas activé
  la transcription en ligne. Rien ne sort du téléphone, sauf la question une fois écrite.
- La qualité de Vosk est correcte pour des questions courtes (environ 20 % de mots erronés sur
  des enregistrements difficiles). Le texte reconnu s'affiche pendant qu'on parle, et la question
  envoyée apparaît telle quelle dans la conversation : une erreur de reconnaissance se voit
  aussitôt.
- L'APK passe d'environ 190 Ko à environ 70 Mo. Pour la première installation, le Wi-Fi est
  conseillé sur le site.
- Sans émulateur, les vérifications automatiques sont : les algorithmes d'image testés sur la JVM,
  Vosk et Tesseract essayés sur Linux avec les mêmes modèles, le lint Android, et la simulation
  du pont dans Playwright. L'essai réel se fait sur un téléphone.
