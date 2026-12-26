// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Service worker de Ragoria (ADR-0048) : démarrage rapide de l'application installée, écran hors
// connexion et réception du « Partager vers Ragoria ». Ne met JAMAIS en cache /api (réponses,
// documents, comptes) : seules les ressources de l'interface le sont.
const VERSION = "ragoria-2026-12-23";
const SHELL = `${VERSION}-interface`;
const SHARE = "ragoria-partage"; // partage reçu, en attente de la confirmation de l'utilisateur
const OFFLINE = "/hors-ligne.html";
const PRECACHE = [OFFLINE, "/hors-ligne.css", "/logo.svg", "/wordmark.svg", "/wordmark-encre.svg", "/icons/icon-192.png"];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(SHELL).then((c) => c.addAll(PRECACHE)).then(() => self.skipWaiting()),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== SHELL && k !== SHARE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname.startsWith("/api/")) return; // toujours le réseau, jamais de copie
  if (url.pathname.startsWith("/__android/")) return; // fichiers partagés, servis par l'application Android
  if (request.method === "POST" && url.pathname === "/partager") {
    event.respondWith(receiveShare(request));
    return;
  }
  if (request.method !== "GET") return;
  if (request.mode === "navigate") {
    event.respondWith(page(request));
    return;
  }
  if (url.pathname.startsWith("/assets/")) {
    event.respondWith(cacheFirst(request)); // fichiers nommés par empreinte : immuables
    return;
  }
  event.respondWith(staleWhileRevalidate(request));
});

// Pages : toujours le réseau (index.html n'est jamais servi périmé) ; sans connexion, l'écran
// « Pas de connexion », puisque rien ne peut être interrogé sans le serveur.
async function page(request) {
  try {
    return await fetch(request);
  } catch {
    const cache = await caches.open(SHELL);
    return (await cache.match(OFFLINE)) || Response.error();
  }
}

async function cacheFirst(request) {
  const cache = await caches.open(SHELL);
  const hit = await cache.match(request);
  if (hit) return hit;
  const response = await fetch(request);
  if (response.ok) cache.put(request, response.clone());
  return response;
}

async function staleWhileRevalidate(request) {
  const cache = await caches.open(SHELL);
  const hit = await cache.match(request);
  const network = fetch(request)
    .then((response) => {
      if (response.ok) cache.put(request, response.clone());
      return response;
    })
    .catch(() => hit || Response.error());
  return hit || network;
}

// « Partager vers Ragoria » : fichiers et texte gardés sur le téléphone, puis la page les propose ;
// rien n'est envoyé au serveur sans que l'utilisateur le confirme.
async function receiveShare(request) {
  try {
    const form = await request.formData();
    const cache = await caches.open(SHARE);
    for (const key of await cache.keys()) await cache.delete(key);
    const files = form.getAll("fichiers").filter((f) => f && typeof f === "object" && f.size > 0);
    const meta = {
      title: String(form.get("title") || ""),
      text: String(form.get("text") || ""),
      url: String(form.get("url") || ""),
      files: files.map((f, i) => ({ id: `/partage/${i}`, name: f.name || `partage-${i + 1}`, type: f.type, size: f.size })),
      at: Date.now(),
    };
    await Promise.all(
      files.map((f, i) =>
        cache.put(`/partage/${i}`, new Response(f, { headers: { "Content-Type": f.type || "application/octet-stream" } })),
      ),
    );
    await cache.put("/partage/meta", new Response(JSON.stringify(meta), { headers: { "Content-Type": "application/json" } }));
    return Response.redirect("/partager?recu=1", 303);
  } catch {
    return Response.redirect("/partager?erreur=1", 303);
  }
}
