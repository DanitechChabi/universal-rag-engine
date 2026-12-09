import { blobStore } from "../_lib/compteurs.js";
import { rechercher } from "../_lib/passerelle.js";

export const maxDuration = 30;

export function POST(request) {
  return rechercher(request, { env: process.env, store: blobStore, fetchFn: fetch, maintenant: Math.floor(Date.now() / 1000) });
}
