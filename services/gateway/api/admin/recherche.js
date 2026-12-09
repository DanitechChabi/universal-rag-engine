import { blobStore } from "../_lib/compteurs.js";
import { recherche } from "../_lib/admin.js";

const ctx = () => ({ env: process.env, store: blobStore, maintenant: Math.floor(Date.now() / 1000), fetchFn: fetch });

export function GET(request) {
  return recherche(request, ctx());
}

export function PUT(request) {
  return recherche(request, ctx());
}

export function POST(request) {
  return recherche(request, ctx());
}
