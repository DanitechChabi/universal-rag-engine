import { blobStore } from "../_lib/compteurs.js";
import { lireQuota } from "../_lib/passerelle.js";

export function GET(request) {
  return lireQuota(request, { env: process.env, store: blobStore, maintenant: Math.floor(Date.now() / 1000) });
}
