# ADR-0036 — Conversation vocale mains libres

- Statut : **acceptée** (3 décembre 2026, choix du porteur du projet : conversation mains libres ;
  voix transcrite par Archivexa, secours local)
- Références : ADR-0035 (IA en ligne Archivexa), ADR-0012 (fournisseurs externes), ADR-0033 (Desktop)

## Contexte

Le porteur du projet veut pouvoir **parler** à l'assistant, comme lors d'un appel : Ragoria écoute,
répond à voix haute, puis réécoute, sans toucher l'écran. Deux transformations sont nécessaires :
la voix en texte (transcription) et le texte de la réponse en voix (lecture).

## Décision

### Déroulé

```
micro (navigateur ou application) ─► fin de phrase détectée (silence)
  ─► POST /api/v1/transcribe (son, ≤ 60 s) ─► texte
  ─► question envoyée comme une question tapée (/chat : mêmes droits, mêmes sources, même audit)
  ─► réponse lue à voix haute (synthèse vocale du système, sur la machine) ─► réécoute
```

- La question transcrite passe par le **même chemin** qu'une question tapée : filtrage des droits,
  citations, journal. Rien n'est contourné.
- Le texte reconnu reste affiché et modifiable : la conversation vocale ne remplace pas la saisie.
- L'utilisateur peut interrompre à tout moment (bouton, ou parler pendant la lecture).

### Transcription (voix → texte)

1. **Par défaut, l'IA en ligne d'Archivexa** : la passerelle (ADR-0035) reçoit le son sur
   `POST /v1/audio/transcriptions` (format compatible OpenAI) et le relaie au premier fournisseur
   disposant d'un modèle de transcription. Premier fournisseur : Groq, modèle `whisper-large-v3-turbo`
   (documentation officielle Groq « Speech to Text » : formats `webm`, `ogg`, `wav`, `mp3`… ; 25 Mo au
   plus en offre gratuite). Comme pour le texte : **rien n'est conservé** par la passerelle (ni son, ni
   texte), quota quotidien par installation ou licence, bascule entre fournisseurs.
2. **Soumise à la politique d'IA de l'organisation** : la voix est une *question* ; elle ne part vers
   l'extérieur que si la politique autorise l'envoi externe des questions et que le plafond de
   consommation n'est pas atteint. Sinon → transcription locale.
3. **Secours local** (étape 2 de la mise en œuvre) : modèle Whisper exécuté sur la machine ou le
   serveur, utilisé si l'externe est interdit ou indisponible. Licence à vérifier avant ajout
   (aucune dépendance AGPL/SSPL) ; taille du modèle à arbitrer pour l'installateur Windows.
   Tant que le secours local n'est pas livré : message clair « dictée indisponible », la saisie reste.

### Lecture (texte → voix)

Synthèse vocale **du système** (API `speechSynthesis` du navigateur / de WebView2), voix française
locale de préférence (`localService`) : rien ne sort de la machine. Les marques de citation `[1]` et
la mise en forme ne sont pas lues.

### Information et traçage

- Avant la première écoute : information de l'utilisateur (« votre voix est transcrite par
  l'IA en ligne d'Archivexa, sans être conservée ») et autorisation du micro par le navigateur.
- Chaque transcription externe est tracée (`ai.external_transcription` : durée, taille, sans contenu).

### Limites retenues

- 60 secondes et 4 Mo au plus par prise de parole (limite des fonctions Vercel : 4,5 Mo par requête).
- Quota quotidien de transcriptions de la passerelle séparé de celui des questions
  (`ESSAI_AUDIO_PAR_JOUR`, `LICENCE_AUDIO_PAR_JOUR`).

## Conséquences

- Nouvelle route API `POST /api/v1/transcribe` ; nouvelle route passerelle ; champ « modèle audio »
  par fournisseur dans la page d'administration de la passerelle.
- Application Windows : l'accès au micro de WebView2 doit être vérifié sur un vrai poste (non
  testable en intégration continue, sans micro).
- La détection de fin de phrase se fait par le niveau sonore : un environnement bruyant peut la
  retarder ; un bouton « J'ai fini » reste disponible.
