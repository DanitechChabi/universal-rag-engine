import { blobStore } from "../_lib/compteurs.js";
import { retirerPartage } from "../_lib/admin.js";

export function POST(request) {
  return retirerPartage(request, { env: process.env, store: blobStore, maintenant: Math.floor(Date.now() / 1000) });
}
