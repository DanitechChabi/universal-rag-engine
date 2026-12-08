import { blobStore } from "../../_lib/compteurs.js";
import { lirePage } from "../../_lib/passerelle.js";

export function POST(request) {
  return lirePage(request, { env: process.env, store: blobStore, fetchFn: fetch, maintenant: Math.floor(Date.now() / 1000) });
}
