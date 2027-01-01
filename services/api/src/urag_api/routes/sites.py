# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Créer un site (ADR-0111) : styles, photothèque, photos et logo envoyés par la personne."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from urag_core import phototheque, site_images
from urag_core.audit import record
from urag_core.site_styles import COLORS, STYLES
from urag_core.site_un_fichier import reduced

from ..deps import CAN_ASK, CurrentUser, get_state, problem, require
from ..state import AppState

router = APIRouter(prefix="/sites", tags=["sites"])
Size = Annotated[int | None, Query(ge=80, le=1600)]
# Une photo ne change jamais sous le même identifiant ; « private » : jamais gardée par un relais.
_KEEP = {"Cache-Control": "private, max-age=604800, immutable", "X-Content-Type-Options": "nosniff"}


@router.get("/options")
def options(_: CurrentUser = Depends(require(*CAN_ASK))):
    """Styles et couleurs proposés dans le formulaire."""
    return {
        "styles": [
            {
                "id": s.id,
                "nom": s.name,
                "description": s.about,
                **{k: dict(s.colors)[f"--{k}"] for k in ("fond", "voile", "texte", "accent")},
            }
            for s in STYLES.values()
        ],
        "couleurs": [{"nom": n, "rgb": c} for n, c in COLORS],
        "photos": len(phototheque.catalogue()),
        "images_max": site_images.MAX_KEPT,
    }


@router.get("/photos")
def photos(
    sujet: str = Query(default="", max_length=1500),
    limite: int = Query(default=24, ge=1, le=300),
    state: AppState = Depends(get_state),
    _: CurrentUser = Depends(require(*CAN_ASK)),
):
    """Photos de la photothèque qui illustrent un sujet ; sans sujet, le catalogue dans son ordre."""
    if not sujet.strip():
        found = list(phototheque.catalogue().values())[:limite]
    else:
        found = phototheque.search(sujet, limite, getattr(state.rag.retriever, "encoder", None))
    return {"photos": [p.data() for p in found], "total": len(phototheque.catalogue())}


def _picture(content: bytes | None, width: int | None) -> Response:
    if content is None:
        raise problem(404, "photo.not_found", "Photo introuvable")
    return Response(reduced(content, width) if width else content, media_type="image/webp", headers=_KEEP)


@router.get("/photos/{photo_id}")
def photo(photo_id: str, largeur: Size = None, _: CurrentUser = Depends(require(*CAN_ASK))):
    return _picture(site_images.bundled(photo_id), largeur)


@router.get("/images")
def my_images(user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)):
    """Photos et logos envoyés par la personne : elle seule les voit."""
    with state.db.org(user.org_id) as conn:
        return {"images": [i.data() for i in site_images.mine(conn, user.user_id).values()]}


@router.post("/images", status_code=201)
async def add_image(
    request: Request,
    logo: bool = False,
    user: CurrentUser = Depends(require(*CAN_ASK)),
    state: AppState = Depends(get_state),
):
    """Garde une photo ou un logo (corps de la requête) : redressé, réduit, sans position GPS ni autre métadonnée."""
    raw = bytearray()
    async for piece in request.stream():
        raw += piece
        if len(raw) > site_images.MAX_UPLOAD:
            raise problem(413, "image.too_large", "Cette image dépasse 15 Mo.")
    return await run_in_threadpool(_keep_image, state, user, bytes(raw), logo)


def _keep_image(state: AppState, user: CurrentUser, raw: bytes, logo: bool) -> dict:
    with state.db.org(user.org_id) as conn:
        try:
            kept = site_images.keep(conn, user.org_id, user.user_id, raw, logo)
        except site_images.ImageRefused as e:
            raise problem(422, "image.refused", str(e)) from e
        record(
            conn, user.org_id, "site.image_add", actor=user.user_id, target_type="site_image", target_id=kept.ref,
            details={"genre": kept.kind},
        )  # fmt: skip
    return kept.data()


@router.get("/images/{ref}")
def my_image(
    ref: str,
    largeur: Size = None,
    user: CurrentUser = Depends(require(*CAN_ASK)),
    state: AppState = Depends(get_state),
):
    with state.db.org(user.org_id) as conn:
        found = site_images.content(conn, user.user_id, [ref])
    return _picture(found.get(ref), largeur)


@router.delete("/images/{ref}", status_code=204)
def remove_image(ref: str, user: CurrentUser = Depends(require(*CAN_ASK)), state: AppState = Depends(get_state)):
    with state.db.org(user.org_id) as conn:
        if not site_images.remove(conn, user.user_id, ref):
            raise problem(404, "photo.not_found", "Photo introuvable")
        record(conn, user.org_id, "site.image_remove", actor=user.user_id, target_type="site_image", target_id=ref)
