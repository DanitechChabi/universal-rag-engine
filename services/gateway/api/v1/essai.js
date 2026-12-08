import { blobStore } from "../_lib/compteurs.js";
import { inscrireEssai } from "../_lib/passerelle.js";

export function POST(request) {
  return inscrireEssai(request, { env: process.env, store: blobStore, maintenant: Math.floor(Date.now() / 1000) });
}
