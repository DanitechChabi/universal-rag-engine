# ADR-0118 — Édition du Microsoft Store : un paquet que Microsoft signe gratuitement

- Statut : proposée
- Date : 26 décembre 2026
- Demandée par le porteur du projet : « Il n'y a pas un moyen pour signer gratuitement l'application d'abord »
- Complète : ADR-0033 (application Windows), 0095 (Explorateur), 0102 (téléchargement public)

## Contexte

L'installateur n'est pas signé. Le contrôle intelligent des applications de Windows 11 le bloque, sans exception possible pour
une seule application. Un certificat coûte de l'argent tous les ans, et les offres étudiées ne citent pas le Bénin. Microsoft
signe gratuitement les paquets MSIX publiés dans son Store.

## Décision

1. **Un paquet MSIX s'ajoute à l'installateur**, sans le remplacer. Même programme, mêmes ressources.
2. **Le paquet n'est pas signé par nous** : le Store le signe après validation. L'identité donnée par Partner Center est
   publique : elle vit dans le dépôt, et un test la contrôle.
3. **Données dans le `LocalState` du paquet.** Ailleurs dans AppData, Windows redirige les écritures vers un espace privé :
   PostgreSQL, Qdrant et l'Explorateur ne verraient pas toujours le même dossier.
   Exception : l'index de recherche, dont les chemins dépasseraient la limite de Windows (260 caractères), va dans
   `%LOCALAPPDATA%\ragoria.index`, que Windows garde dans le paquet.
4. **Windows fait ce qu'il sait faire** : mises à jour par le Store, ouverture au démarrage par une tâche déclarée, que la
   personne règle aussi dans les Paramètres de Windows.
5. **Base vide livrée, PostgreSQL lancé directement.** `initdb` et `pg_ctl` passent par `cmd.exe`. Ce programme de Windows
   perd l'identité du paquet, et n'a donc plus le droit d'ouvrir ceux de Ragoria. La fabrication crée une base vide ; au
   premier lancement, Ragoria la copie et lui donne un mot de passe propre à l'ordinateur. PostgreSQL vérifie aussi sa version
   par `cmd.exe` : un petit relais (`apps/desktop/msix/relais.rs`) prend sa place, et refuse toute autre commande.
6. **Version décalée d'un cran** (0.4.0 devient 1.4.0.0), pour toutes les versions : l'ordre est conservé.
7. **Essai avant tout envoi** : la construction installe le paquet et attend que Ragoria soit prêt.

## Alternatives écartées

- **Certificat auto-signé** : refusé chez les clients.
- **SignPath Foundation** : réservée aux logiciels entièrement libres.
- **Azure Artifact Signing** : États-Unis, Canada, Union européenne et Royaume-Uni seulement.
- **Installateur `.exe` dans le Store** : il doit déjà être signé.

## Conséquences et limites

- La désinstallation supprime les données : à dire dans la fiche du Store. Une sauvegarde hors du dossier reste à prévoir.
- Aucune reprise des données de l'installateur.
- Les menus « Demander à Ragoria » et « Lire ce dossier » manquent : un paquet exige pour cela un composant à écrire.
- `runFullTrust` est une autorisation restreinte : Microsoft l'examine, l'acceptation n'est pas garantie.
- L'installateur téléchargé depuis le site reste bloqué par le contrôle intelligent des applications.
