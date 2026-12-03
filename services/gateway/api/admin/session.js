import { blobStore } from "../_lib/compteurs.js";
import { connexion, deconnexion } from "../_lib/admin.js";

export function POST(request) {
  return connexion(request, { env: process.env, store: blobStore, maintenant: Math.floor(Date.now() / 1000) });
}

export function DELETE() {
  return deconnexion();
}
