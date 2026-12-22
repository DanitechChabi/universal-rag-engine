// /v1/partages et /v1/partages/<id> : une seule fonction (la règle de vercel.json passe l'identifiant en paramètre).
import { blobStore } from "../_lib/compteurs.js";
import { arreter, creer, lire, modifier } from "../_lib/partages.js";

const ctx = () => ({ env: process.env, store: blobStore, maintenant: Math.floor(Date.now() / 1000) });

export const POST = (request) => creer(request, ctx());
export const GET = (request) => lire(request, ctx());
export const PUT = (request) => modifier(request, ctx());
export const DELETE = (request) => arreter(request, ctx());
