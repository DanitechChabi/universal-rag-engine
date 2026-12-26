# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Fournisseurs de messagerie : serveur, et mot de passe à utiliser (ADR-0092).

Seules les adresses **lues dans la documentation officielle** du fournisseur sont écrites ici :

- Gmail : developers.google.com/gmail/imap (``imap.gmail.com``, 993, SSL) ; mot de passe d'application,
  validation en deux étapes requise : support.google.com/accounts/answer/185833 ;
- iCloud : support.apple.com/102525 ; Yahoo : help.yahoo.com/kb/SLN4075.html ;
- La Poste : aide.laposte.net (« Comment paramétrer un logiciel de messagerie ») ;
- Zoho : zoho.com/mail/help/imap-access.html ;
- Outlook.com, Hotmail, Live : l'authentification par mot de passe est supprimée depuis le 16 septembre
  2024 (support.microsoft.com, « Modern Authentication Methods now needed… ») : refus expliqué.

Pour les autres domaines, ``imap.<domaine>`` puis ``mail.<domaine>`` sont **essayés** (certificat
vérifié) ; sinon la personne indique le serveur que lui donne son hébergeur.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Provider:
    id: str
    name: str
    host: str | None
    app_password: bool = False
    help_url: str | None = None  # page officielle où créer le mot de passe d'application
    blocked: str | None = None


GMAIL = Provider("gmail", "Gmail", "imap.gmail.com", True, "https://myaccount.google.com/apppasswords")
ICLOUD = Provider("icloud", "iCloud", "imap.mail.me.com", True, "https://account.apple.com/account/manage")
YAHOO = Provider("yahoo", "Yahoo", "imap.mail.yahoo.com", True, "https://login.yahoo.com/account/security")
LAPOSTE = Provider("laposte", "La Poste", "imap.laposte.net")
ZOHO = Provider("zoho", "Zoho Mail", "imap.zoho.com", False, "https://www.zoho.com/mail/help/imap-access.html")
OUTLOOK = Provider(
    "outlook",
    "Outlook.com",
    None,
    help_url="https://support.microsoft.com/office/c5d65390-9676-4763-b41f-d7986499a90d",
    blocked="Microsoft n'accepte plus de mot de passe pour lire une boîte Outlook.com, Hotmail ou Live depuis une "
    "autre application. Solution : dans Outlook.com, transférez vos courriels vers une boîte Gmail, Yahoo ou "
    "autre, puis connectez cette boîte.",
)

_EXACT = {
    "gmail.com": GMAIL,
    "googlemail.com": GMAIL,
    "icloud.com": ICLOUD,
    "me.com": ICLOUD,
    "mac.com": ICLOUD,
    "ymail.com": YAHOO,
    "rocketmail.com": YAHOO,
    "laposte.net": LAPOSTE,
    "zoho.com": ZOHO,
    "zohomail.com": ZOHO,
    "msn.com": OUTLOOK,
}
_PREFIX = {"yahoo": YAHOO, "outlook": OUTLOOK, "hotmail": OUTLOOK, "live": OUTLOOK}


def provider_for(address: str) -> Provider | None:
    domain = address.rpartition("@")[2].strip().lower()
    if domain in _EXACT:
        return _EXACT[domain]
    # « yahoo.fr », « hotmail.co.uk » : le nom de la marque suivi seulement d'une terminaison de pays.
    name, _, rest = domain.partition(".")
    if name in _PREFIX and rest in {
        "com",
        "fr",
        "be",
        "ca",
        "ch",
        "de",
        "es",
        "it",
        "co.uk",
        "com.br",
        "co.in",
        "nl",
        "pt",
    }:
        return _PREFIX[name]
    return None


def candidates(address: str) -> list[str]:
    """Serveurs à essayer, dans l'ordre."""
    known = provider_for(address)
    if known is not None:
        return [known.host] if known.host else []
    domain = address.rpartition("@")[2].strip().lower()
    return [f"imap.{domain}", f"mail.{domain}"] if domain else []
