import { magasin } from "../../_lib/magasin.js";
import { transcrire } from "../../_lib/passerelle.js";

export function POST(request) {
  return transcrire(request, { env: process.env, store: magasin, fetchFn: fetch, maintenant: Math.floor(Date.now() / 1000) });
}
