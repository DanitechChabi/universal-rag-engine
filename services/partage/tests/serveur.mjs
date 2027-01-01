// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Serveur d'essai : la page de lecture avec les vraies règles de vercel.json, et le vrai code de la passerelle avec
// un stockage en mémoire. « node serveur.mjs <port> ». Rien ne sort de l'ordinateur.
import { readFile } from "node:fs/promises";
import { createServer } from "node:http";
import { dirname, extname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { signerEssai } from "../../gateway/api/_lib/jetons.js";
import { arreter, creer, lire, modifier, retirer } from "../../gateway/api/_lib/partages.js";
import { memoire } from "../../gateway/tests/memoire.js";

const RACINE = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const TYPES = { ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".woff2": "font/woff2" };
const SECRET = "essai-".repeat(8);
const env = { PASSERELLE_SECRET: SECRET };
const maintenant = () => Math.floor(Date.now() / 1000);

export async function demarrer(port = 0) {
  const store = memoire({ maintenant }); // le même que les essais de la passerelle : un nouveau geste ne peut pas y manquer
  const pages = store.m;
  const jeton = signerEssai(SECRET, "3f1c2b9e-1d2c-4a5b-8c6d-112233445566", maintenant(), 7);
  const { rewrites, headers } = JSON.parse(await readFile(join(RACINE, "vercel.json"), "utf-8"));
  const motif = (source) => new RegExp(`^${source.replace(/:id\((.+)\)$/, "($1)")}$`);

  const passerelle = async (req, corps) => {
    const requete = new Request(`http://essai${req.url}`, {
      method: req.method,
      headers: { authorization: `Bearer ${jeton}`, ...(req.headers["x-ragoria-gestion"] ? { "x-ragoria-gestion": req.headers["x-ragoria-gestion"] } : {}) },
      ...(corps.length ? { body: corps } : {}),
    });
    const ctx = { env, store, maintenant: maintenant() };
    if (req.method === "POST" && req.url === "/essai/retirer") {
      return new Response(null, { status: (await retirer(corps.toString(), ctx)) ? 204 : 404 });
    }
    return { POST: creer, GET: lire, PUT: modifier, DELETE: arreter }[req.method](requete, ctx);
  };

  const serveur = createServer(async (req, res) => {
    try {
      const chemin = new URL(req.url, "http://x").pathname;
      if (chemin.startsWith("/v1/") || chemin.startsWith("/essai/")) {
        const morceaux = [];
        for await (const m of req) morceaux.push(m);
        const r = await passerelle(req, Buffer.concat(morceaux));
        res.writeHead(r.status, Object.fromEntries(r.headers));
        return res.end(Buffer.from(await r.arrayBuffer()));
      }
      const regle = rewrites.find((x) => motif(x.source).test(chemin));
      const fichier = join(RACINE, regle ? regle.destination : chemin === "/" ? "/index.html" : chemin);
      for (const h of headers) if (motif(h.source).test(chemin)) for (const { key, value } of h.headers) res.setHeader(key, value);
      const contenu = fichier.startsWith(RACINE) && TYPES[extname(fichier)] ? await readFile(fichier).catch(() => null) : null;
      res.setHeader("content-type", contenu ? TYPES[extname(fichier)] : "text/plain");
      res.writeHead(contenu ? 200 : 404);
      res.end(contenu ?? "404");
    } catch (e) {
      res.writeHead(500);
      res.end(String(e));
    }
  });
  await new Promise((ok) => serveur.listen(port, "127.0.0.1", ok));
  return { adresse: `http://127.0.0.1:${serveur.address().port}`, pages, fermer: () => serveur.close() };
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const { adresse } = await demarrer(Number(process.argv[2]) || 8099);
  console.log(`Page de lecture et passerelle d'essai : ${adresse}`);
}
