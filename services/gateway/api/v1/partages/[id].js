import { blobStore } from "../../_lib/compteurs.js";
import { arreter, lire, modifier } from "../../_lib/partages.js";

const ctx = () => ({ env: process.env, store: blobStore, maintenant: Math.floor(Date.now() / 1000) });

export const GET = (request) => lire(request, ctx());
export const PUT = (request) => modifier(request, ctx());
export const DELETE = (request) => arreter(request, ctx());
