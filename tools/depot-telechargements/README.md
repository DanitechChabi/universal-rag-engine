# Ragoria : téléchargements

Ce dépôt contient les installateurs de Ragoria pour Windows, et rien d'autre. Le code source n'y est pas publié.

- **Télécharger** : [ragoria.vercel.app](https://ragoria.vercel.app/#telecharger), ou la
  [dernière version](../../releases/latest).
- **Il faut** : Windows 10 ou 11, 64 bits.

## Vérifier le fichier reçu

Chaque version affiche l'empreinte SHA-256 de son installateur. Dans PowerShell, à côté du fichier :

```powershell
(Get-FileHash .\Ragoria_*_x64-setup.exe).Hash
```

Si les deux empreintes sont identiques, le fichier est celui qu'Archivexa a publié. L'installateur ne porte pas encore de
certificat de signature : Windows affiche donc un avertissement au premier lancement.

Ragoria est édité par Archivexa.
