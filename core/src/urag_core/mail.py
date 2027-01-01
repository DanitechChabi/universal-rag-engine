# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Courriels automatiques (ADR-0075) : bienvenue, mot de passe oublié, identifiants de démonstration.

Envoi par SMTP standard (bibliothèque standard) : le serveur de l'organisation, sinon celui de
l'installation (`URAG_SMTP_*`). Sans serveur déclaré, rien n'est envoyé. Quand l'hébergeur bloque les
ports SMTP (fréquent chez les hébergeurs grand public), l'envoi passe par l'API web de Brevo en HTTPS
(`brevo_api`, documentation officielle : POST https://api.brevo.com/v3/smtp/email, en-tête `api-key`).

Chaque message est double (texte et HTML), marqué « envoi automatique » et dit en une phrase pourquoi
il a été envoyé. Le courriel de mot de passe oublié porte un **mot-sceau** affiché au même moment sur
l'écran où la personne a fait la demande : un courriel sans ce mot, ou avec un autre, n'est pas de
Ragoria (protection contre l'hameçonnage).

Aucun mot de passe n'est jamais écrit dans un courriel : on y envoie l'identifiant et un lien à usage
unique pour choisir son mot de passe.
"""

from __future__ import annotations

import html
import re
import smtplib
import ssl
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid

import httpx

# Assez court pour répondre avant qu'un relais (Codespaces, Cloudflare…) ne coupe la requête d'essai.
TIMEOUT_S = 10.0
EMAIL = re.compile(r"^[^@\s<>\"',;]{1,64}@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9-]{1,63})+$")
SECURITY = ("starttls", "ssl", "none", "brevo_api")
BREVO_URL = "https://api.brevo.com/v3/smtp/email"
BREVO_TRANSPORT: httpx.BaseTransport | None = None  # remplacé dans les tests

# Mots-sceaux : courts, sans accent, faciles à reconnaître d'un coup d'œil.
SEALS = (
    "AMBRE", "BALSA", "CEDRE", "DUNE", "ECLAT", "FARO", "GALET", "HOULE", "IRIS", "JADE", "KORA",
    "LAGON", "MISTRAL", "NACRE", "OPALE", "PERLE", "QUARTZ", "RIVAGE", "SAULE", "TOPAZE", "ULMEN",
    "VELOURS", "ZENITH", "ARGILE", "BRUME", "COMETE", "ETOILE", "FJORD", "GRENAT", "LUNE",
)  # fmt: skip


class MailError(Exception):
    """Envoi impossible : message lisible, sans secret."""


@dataclass(frozen=True)
class MailConfig:
    host: str
    port: int
    security: str
    username: str | None
    password: str | None
    from_email: str
    from_name: str
    origin: str = "organisation"  # organisation | installation


@dataclass(frozen=True)
class Mail:
    to: str
    subject: str
    text: str
    html: str
    kind: str  # welcome | reset | demo | google | test


# Remplacé dans les tests (ou par un envoi différé) : reçoit la configuration et le message prêt.
SENDER: Callable[[MailConfig, EmailMessage], None] | None = None


def valid_email(value: str | None) -> bool:
    return bool(value) and len(value) <= 254 and EMAIL.match(value) is not None


def _clean(value: str, limit: int = 200) -> str:
    """Texte sûr pour un en-tête ou une phrase : sans caractère de contrôle ni retour à la ligne."""
    return re.sub(r"[\x00-\x1f\x7f]+", " ", str(value or "")).strip()[:limit]


def build(config: MailConfig, mail: Mail) -> EmailMessage:
    if not valid_email(mail.to):
        raise MailError("Adresse du destinataire invalide")
    msg = EmailMessage()
    msg["Subject"] = _clean(mail.subject, 180)
    msg["From"] = formataddr((_clean(config.from_name, 80) or "Ragoria", config.from_email))
    msg["To"] = mail.to
    msg["Date"] = formatdate(localtime=False)
    msg["Message-ID"] = make_msgid(domain=config.from_email.rsplit("@", 1)[-1])
    msg["Auto-Submitted"] = "auto-generated"  # RFC 3834 : pas de réponse automatique en retour
    msg["X-Auto-Response-Suppress"] = "All"
    msg.set_content(mail.text)
    msg.add_alternative(mail.html, subtype="html")
    return msg


def _send_brevo(config: MailConfig, mail: Mail) -> None:
    """API transactionnelle Brevo, en HTTPS : passe là où les ports SMTP sont bloqués."""
    payload = {
        "sender": {"name": _clean(config.from_name, 70) or "Ragoria", "email": config.from_email},
        "to": [{"email": mail.to}],
        "subject": _clean(mail.subject, 180),
        "htmlContent": mail.html,
        "textContent": mail.text,
    }
    try:
        with httpx.Client(timeout=TIMEOUT_S, transport=BREVO_TRANSPORT) as client:
            r = client.post(
                BREVO_URL, json=payload, headers={"api-key": config.password or "", "accept": "application/json"}
            )
    except httpx.HTTPError as e:
        raise MailError(f"Brevo est injoignable depuis le serveur : {type(e).__name__}") from e
    if r.status_code in (200, 201, 202):
        return
    try:
        reason = _clean(r.json().get("message") or "", 200)
    except ValueError:
        reason = ""
    if r.status_code == 401:
        raise MailError("Brevo refuse la clé API : collez une clé API (xkeysib-…), pas une clé SMTP")
    raise MailError(f"Brevo refuse l'envoi ({r.status_code})" + (f" : {reason}" if reason else ""))


def send(config: MailConfig, mail: Mail) -> None:
    message = build(config, mail)
    if SENDER is not None:
        SENDER(config, message)
        return
    if config.security == "brevo_api":
        _send_brevo(config, mail)
        return
    try:
        if config.security == "ssl":
            client: smtplib.SMTP = smtplib.SMTP_SSL(
                config.host, config.port, timeout=TIMEOUT_S, context=ssl.create_default_context()
            )
        else:
            client = smtplib.SMTP(config.host, config.port, timeout=TIMEOUT_S)
        with client:
            client.ehlo()
            if config.security == "starttls":
                client.starttls(context=ssl.create_default_context())
                client.ehlo()
            if config.username:
                client.login(config.username, config.password or "")
            client.send_message(message)
    except smtplib.SMTPAuthenticationError as e:
        raise MailError("Le serveur de courriel refuse l'identifiant ou le mot de passe") from e
    except smtplib.SMTPRecipientsRefused as e:
        raise MailError("Le serveur de courriel refuse l'adresse du destinataire") from e
    except (TimeoutError, smtplib.SMTPServerDisconnected) as e:
        if isinstance(e, smtplib.SMTPServerDisconnected) and "timed out" not in str(e):
            raise MailError("Le serveur de courriel a coupé la connexion : vérifiez le port et le chiffrement") from e
        raise MailError(
            f"{config.host} ne répond pas sur le port {config.port} : l'hébergeur de Ragoria bloque sans doute"
            " les envois SMTP. Avec Brevo, choisissez « API Brevo (HTTPS) »."
        ) from e
    except ConnectionRefusedError as e:
        raise MailError(f"{config.host} refuse la connexion sur le port {config.port}") from e
    except (smtplib.SMTPException, OSError, ssl.SSLError) as e:
        raise MailError(f"Envoi impossible : {type(e).__name__}") from e


# ------------------------------------------------------------------ mise en page


def _frame(org: str, title: str, paragraphs: list[str], *, button: tuple[str, str] | None = None,
           extra_html: str = "", why: str) -> str:  # fmt: skip
    """HTML sobre « Encre et or », lisible sans images ni styles externes (messageries restrictives)."""
    e = html.escape
    body = "".join(f'<p style="margin:0 0 14px">{p}</p>' for p in paragraphs)
    cta = ""
    if button:
        label, url = button
        cta = (
            f'<p style="margin:22px 0"><a href="{e(url, quote=True)}" style="display:inline-block;'
            "background:#17150f;color:#f4f0e6;text-decoration:none;padding:12px 22px;border-radius:999px;"
            f'font-weight:600;border-bottom:2px solid #e9b949">{e(label)}</a></p>'
            f'<p style="margin:0 0 14px;font-size:12px;color:#6b665b">Si le bouton ne s\'ouvre pas, copiez '
            f'cette adresse : <br><span style="word-break:break-all">{e(url)}</span></p>'
        )
    return (
        '<!doctype html><html lang="fr"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"></head>'
        '<body style="margin:0;background:#f8f6f1;padding:24px 12px;font:15px/1.6 -apple-system,Segoe UI,'
        'Roboto,Helvetica,Arial,sans-serif;color:#17150f">'
        '<div style="max-width:520px;margin:0 auto;background:#fffefb;border:1px solid #e8e3d8;'
        'border-radius:16px;padding:28px 26px">'
        '<div style="letter-spacing:.32em;font-weight:300;font-size:18px">RAGORIA</div>'
        '<div style="height:1px;width:56px;margin:10px 0 22px;background:#e9b949"></div>'
        f'<h1 style="font-size:20px;line-height:1.3;margin:0 0 16px">{e(title)}</h1>'
        f"{body}{extra_html}{cta}"
        '<div style="height:1px;background:#ece7dc;margin:24px 0 14px"></div>'
        f'<p style="margin:0;font-size:12px;color:#6b665b">{e(why)}<br>{e(org)} · envoi automatique, '
        "ne pas répondre.</p></div></body></html>"
    )


def _when(value: datetime) -> str:
    return value.strftime("%d/%m/%Y à %H:%M (UTC)")


def welcome(*, org: str, to: str, name: str, login: str, app_url: str, set_password_url: str | None,
            expires: datetime | None, demo_days: int | None = None) -> Mail:  # fmt: skip
    """Bienvenue (compte créé par un administrateur) ou identifiants de démonstration."""
    org, name, login = _clean(org), _clean(name), _clean(login, 120)
    e = html.escape
    demo = demo_days is not None
    subject = "Vos accès à la démonstration Ragoria" if demo else f"Bienvenue sur Ragoria — {org}"
    lead = (
        f"Votre compte de démonstration est ouvert pour {demo_days} jours : posez vos questions aux documents "
        "d'exemple, Ragoria répond en citant ses sources."
        if demo
        else f"Un compte vient d'être ouvert pour vous dans l'espace Ragoria de {org}."
    )
    choose = (
        f"Choisissez votre mot de passe avec le lien ci-dessous (valable jusqu'au {_when(expires)}, une seule fois)."
        if set_password_url and expires
        else "Votre administrateur vous indique comment vous connecter."
    )
    if demo:
        choose += " Le mot de passe affiché lors de votre demande reste valable."
    why = (
        "Vous recevez ce courriel parce qu'une démonstration a été demandée avec cette adresse."
        if demo
        else "Vous recevez ce courriel parce qu'un administrateur a créé votre compte."
    )
    text = (
        f"Bonjour {name},\n\n{lead}\n\nIdentifiant : {login}\nAdresse : {app_url}\n\n{choose}\n"
        + (f"{set_password_url}\n" if set_password_url else "")
        + f"\n{why}\n{org} · envoi automatique, ne pas répondre.\n"
    )
    ident = (
        '<p style="margin:0 0 14px;padding:12px 14px;background:#f8f6f1;border-radius:10px;'
        f'font-family:ui-monospace,Menlo,Consolas,monospace">Identifiant : <strong>{e(login)}</strong></p>'
    )
    page = _frame(
        org,
        "Vos accès à la démonstration" if demo else "Bienvenue sur Ragoria",
        [f"Bonjour {e(name)},", e(lead), e(choose)],
        extra_html=ident,
        button=("Choisir mon mot de passe", set_password_url) if set_password_url else ("Ouvrir Ragoria", app_url),
        why=why,
    )
    return Mail(to=to, subject=subject, text=text, html=page, kind="demo" if demo else "welcome")


def google_welcome(*, org: str, to: str, name: str, app_url: str) -> Mail:
    """Compte créé à la première connexion avec Google : pas de mot de passe, la connexion passe par Google."""
    org, name = _clean(org), _clean(name)
    e = html.escape
    lead = f"Votre compte Ragoria de {org} a été créé à votre première connexion avec Google."
    hint = "Pour revenir, choisissez « Continuer avec Google » sur l'écran de connexion : aucun mot de passe à retenir."
    why = "Vous recevez ce courriel parce que votre adresse Google vient d'ouvrir un compte."
    text = f"Bonjour {name},\n\n{lead}\n{hint}\n\n{app_url}\n\n{why}\n{org} · envoi automatique, ne pas répondre.\n"
    page = _frame(org, "Bienvenue sur Ragoria", [f"Bonjour {e(name)},", e(lead), e(hint)],
                  button=("Ouvrir Ragoria", app_url), why=why)  # fmt: skip
    return Mail(to=to, subject=f"Bienvenue sur Ragoria — {org}", text=text, html=page, kind="google")


def reset(*, org: str, to: str, name: str, login: str, code: str, link: str, seal: str,
          expires: datetime) -> Mail:  # fmt: skip
    org, name, login = _clean(org), _clean(name), _clean(login, 120)
    e = html.escape
    lead = "Vous avez demandé à changer votre mot de passe Ragoria."
    seal_line = f"Mot-sceau : {seal} — il est affiché sur l'écran où vous avez fait la demande."
    use = f"Le lien et le code sont valables jusqu'au {_when(expires)}, une seule fois."
    ignore = "Vous n'avez rien demandé ? Ignorez ce courriel : votre mot de passe ne change pas."
    why = "Vous recevez ce courriel parce que « Mot de passe oublié » a été demandé pour votre compte."
    text = (
        f"Bonjour {name},\n\n{lead}\n\n{seal_line}\n\nIdentifiant : {login}\nCode : {code}\n{link}\n\n{use}\n"
        f"{ignore}\n\n{why}\n{org} · envoi automatique, ne pas répondre.\n"
    )
    extra = (
        '<p style="margin:0 0 14px;padding:12px 14px;border:1px solid #e9b949;border-radius:10px">'
        '<span style="font-size:12px;letter-spacing:.08em;text-transform:uppercase;color:#6b665b">Mot-sceau</span><br>'
        f'<strong style="font-size:20px;letter-spacing:.18em">{e(seal)}</strong><br>'
        '<span style="font-size:12px;color:#6b665b">Le même mot est affiché sur l\'écran de votre demande. '
        "S'il diffère, ce courriel n'est pas de Ragoria.</span></p>"
        '<p style="margin:0 0 14px;font-family:ui-monospace,Menlo,Consolas,monospace">'
        f"Identifiant : <strong>{e(login)}</strong><br>Code : <strong>{e(code)}</strong></p>"
    )
    page = _frame(org, "Changer votre mot de passe", [f"Bonjour {e(name)},", e(lead), e(use), e(ignore)],
                  extra_html=extra, button=("Choisir un nouveau mot de passe", link), why=why)  # fmt: skip
    return Mail(to=to, subject=f"Ragoria — mot de passe ({seal})", text=text, html=page, kind="reset")


def trial_message(*, org: str, to: str, origin: str) -> Mail:
    org = _clean(org)
    e = html.escape
    lead = "Ce courriel d'essai confirme que Ragoria peut écrire : bienvenue et mot de passe oublié partiront ainsi."
    source = "serveur déclaré par l'organisation" if origin == "organisation" else "serveur de l'installation"
    why = "Vous recevez ce courriel parce que vous avez demandé un essai dans l'administration."
    text = f"{lead}\nServeur utilisé : {source}.\n\n{why}\n{org} · envoi automatique, ne pas répondre.\n"
    page = _frame(org, "Courriel d'essai", [e(lead), e(f"Serveur utilisé : {source}.")], why=why)
    return Mail(to=to, subject="Ragoria — courriel d'essai", text=text, html=page, kind="test")
