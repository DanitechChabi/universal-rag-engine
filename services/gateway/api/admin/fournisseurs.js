import { blobStore } from "../_lib/compteurs.js";
import { enregistrer, lister } from "../_lib/admin.js";

const ctx = () => ({ env: process.env, store: blobStore, maintenant: Math.floor(Date.now() / 1000) });

export function GET(request) {
  return lister(request, ctx());
}

export function PUT(request) {
  return enregistrer(request, ctx());
}
