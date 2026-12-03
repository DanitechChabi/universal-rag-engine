import { blobStore } from "../_lib/compteurs.js";
import { tester } from "../_lib/admin.js";

export function POST(request) {
  return tester(request, { env: process.env, store: blobStore, maintenant: Math.floor(Date.now() / 1000), fetchFn: fetch });
}
