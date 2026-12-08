import { modeles } from "../_lib/passerelle.js";

export function GET(request) {
  return modeles(request, { env: process.env, maintenant: Math.floor(Date.now() / 1000) });
}
