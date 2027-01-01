# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Outlook et Gmail reliés en un clic, lecture seule (ADR-0096).

Même résultat que la boîte IMAP (ADR-0092) — une conversation est un document, une pièce jointe aussi — mais
sans mot de passe : la personne donne son accord chez Microsoft ou Google (``Mail.Read``, ``gmail.readonly``),
et le jeton est renouvelé par le relais de connexion Archivexa.

Ces services comptent chaque demande. La synchronisation est donc **économe** : la liste des conversations ne
coûte presque rien, et les détails ne sont demandés que pour celles qui ont changé. À la première lecture, les
conversations les plus récentes arrivent d'abord ; les plus anciennes suivent, passage après passage.
"""

from .gmail import GmailConnector
from .outlook import OutlookConnector

__all__ = ["GmailConnector", "OutlookConnector"]
