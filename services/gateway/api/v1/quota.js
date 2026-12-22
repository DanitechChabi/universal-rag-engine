import { magasin } from "../_lib/magasin.js";
import { lireQuota } from "../_lib/passerelle.js";

export function GET(request) {
  return lireQuota(request, { env: process.env, store: magasin, maintenant: Math.floor(Date.now() / 1000) });
}
