import { blobStore } from "../_lib/compteurs.js";
import { etat } from "../_lib/passerelle.js";

export function GET() {
  return etat(process.env, blobStore);
}
