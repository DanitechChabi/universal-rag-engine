import { blobStore } from "../../_lib/compteurs.js";
import { transcrire } from "../../_lib/passerelle.js";

export function POST(request) {
  return transcrire(request, { env: process.env, store: blobStore, fetchFn: fetch, maintenant: Math.floor(Date.now() / 1000) });
}
