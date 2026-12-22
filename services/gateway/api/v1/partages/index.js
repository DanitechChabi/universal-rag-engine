import { blobStore } from "../../_lib/compteurs.js";
import { creer } from "../../_lib/partages.js";

export function POST(request) {
  return creer(request, { env: process.env, store: blobStore, maintenant: Math.floor(Date.now() / 1000) });
}
