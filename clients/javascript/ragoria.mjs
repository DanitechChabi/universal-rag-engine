// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Client JavaScript de l'API publique de Ragoria (ADR-0084).
// Un fichier, aucune dépendance : Node 18 ou plus (fetch intégré), Deno, Bun.
// À utiliser côté serveur seulement : la clé ne doit jamais partir dans une page web.
//
//   import { Ragoria } from "./ragoria.mjs";
//   const rg = new Ragoria("https://mon-ragoria.example", process.env.RAGORIA_KEY);
//   const r = await rg.ask("Quelle est la procédure pour une demande d'achat ?");
//   console.log(r.answer, r.citations.map((c) => `${c.title} (${c.pages ?? "sans page"})`));

export const VERSION = "1.0.0";

/** Erreur renvoyée par l'API : status HTTP, code stable (ex. « api.quota_exceeded »), titre lisible. */
export class RagoriaError extends Error {
  constructor(status, code, title, retryAfter = null) {
    super(`${status} ${code} : ${title}`);
    this.name = "RagoriaError";
    this.status = status;
    this.code = code;
    this.title = title;
    this.retryAfter = retryAfter;
  }
}

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

export class Ragoria {
  /**
   * @param {string} baseUrl adresse de l'installation, sans /api/public/v1
   * @param {string} apiKey clé rgr_…
   * @param {{ retries?: number, fetch?: typeof fetch }} [options]
   */
  constructor(baseUrl, apiKey, options = {}) {
    if (!apiKey || !apiKey.startsWith("rgr_")) throw new Error("clé d'API invalide : elle commence par rgr_");
    this.root = `${baseUrl.replace(/\/+$/, "")}/api/public/v1`;
    this.headers = { Authorization: `Bearer ${apiKey}` };
    this.retries = Math.max(0, options.retries ?? 2);
    this.fetch = options.fetch ?? globalThis.fetch;
    /** En-têtes de quota et de débit du dernier appel. */
    this.lastQuota = {};
  }

  async #send(method, path, { body, params, idempotent = false, raw = false } = {}) {
    const url = new URL(this.root + path);
    for (const [k, v] of Object.entries(params ?? {})) if (v !== undefined && v !== null) url.searchParams.set(k, String(v));
    const headers = { ...this.headers };
    if (body !== undefined) headers["Content-Type"] = "application/json";
    // Même valeur pour chaque nouvel essai : la requête n'est jamais comptée deux fois.
    if (idempotent) headers["Idempotency-Key"] = crypto.randomUUID();
    for (let attempt = 0; ; attempt++) {
      let r;
      try {
        r = await this.fetch(url, { method, headers, body: body === undefined ? undefined : JSON.stringify(body), redirect: "manual" });
      } catch (err) {
        if (attempt < this.retries && (idempotent || method === "GET")) {
          await sleep(Math.min(2 ** attempt, 8) * 1000);
          continue;
        }
        throw err;
      }
      this.#quota(r);
      if (r.status >= 400) {
        const error = await toError(r);
        if (attempt < this.retries && error.code === "api.rate_limited") {
          await sleep(Math.min(error.retryAfter ?? 1, 60) * 1000);
          continue;
        }
        if (attempt < this.retries && error.code === "idempotency.in_progress") {
          await sleep((1 + attempt) * 1000);
          continue;
        }
        throw error;
      }
      return raw ? r : r.json();
    }
  }

  #quota(r) {
    this.lastQuota = {};
    r.headers.forEach((value, name) => {
      if (name.startsWith("x-quota") || name.startsWith("ratelimit")) this.lastQuota[name] = value;
    });
  }

  /** La clé, le compte dont elle porte les droits, l'offre et le quota du mois. */
  me() {
    return this.#send("GET", "/me");
  }

  usage() {
    return this.#send("GET", "/usage");
  }

  /**
   * Réponse citée : answer, insufficient, citations, conversation_id, usage.
   * @param {string} question
   * @param {{ conversationId?: string, spaceIds?: string[], documentIds?: string[], task?: string, web?: boolean }} [o]
   */
  ask(question, o = {}) {
    return this.#send("POST", "/questions", { body: questionBody(question, o), idempotent: true });
  }

  /** Réponse au fil de l'eau : itère sur { event, data } (progression, meta, token, citations, done, error). */
  async *askStream(question, o = {}) {
    const r = await this.fetch(`${this.root}/questions`, {
      method: "POST",
      headers: { ...this.headers, "Content-Type": "application/json" },
      body: JSON.stringify({ ...questionBody(question, o), stream: true }),
    });
    this.#quota(r);
    if (r.status >= 400) throw await toError(r);
    const decoder = new TextDecoder();
    let buffer = "";
    for await (const chunk of r.body) {
      buffer += decoder.decode(chunk, { stream: true });
      let cut;
      while ((cut = buffer.indexOf("\n\n")) >= 0) {
        const block = buffer.slice(0, cut);
        buffer = buffer.slice(cut + 2);
        const parsed = parseEvent(block);
        if (parsed) yield parsed;
      }
    }
    const last = parseEvent(buffer);
    if (last) yield last;
  }

  /** Passages pertinents (document, pages, extrait, score), sans réponse rédigée. */
  async search(query, { limit = 10, spaceIds, documentIds } = {}) {
    const body = clean({ query, limit, space_ids: spaceIds, document_ids: documentIds });
    return (await this.#send("POST", "/search", { body, idempotent: true })).items;
  }

  conversation(conversationId) {
    return this.#send("GET", `/conversations/${encodeURIComponent(conversationId)}`);
  }

  spaces() {
    return this.#send("GET", "/spaces");
  }

  /** Tous les documents lisibles par la clé, page après page. */
  async *documents({ q, spaceId, ready, pageSize = 100 } = {}) {
    let cursor;
    do {
      const page = await this.#send("GET", "/documents", { params: { q, space_id: spaceId, ready, limit: pageSize, cursor } });
      yield* page.items;
      cursor = page.next_cursor;
    } while (cursor);
  }

  document(documentId) {
    return this.#send("GET", `/documents/${encodeURIComponent(documentId)}`);
  }

  /** Contenu d'un document : { bytes } , ou { link } quand la source donne un lien. */
  async download(documentId) {
    const r = await this.#send("GET", `/documents/${encodeURIComponent(documentId)}/content`, { raw: true });
    if (r.status >= 300 && r.status < 400) return { link: r.headers.get("location") };
    return { bytes: new Uint8Array(await r.arrayBuffer()), type: r.headers.get("content-type") };
  }
}

function questionBody(question, o) {
  return clean({
    question,
    conversation_id: o.conversationId,
    space_ids: o.spaceIds,
    document_ids: o.documentIds,
    task: o.task,
    web: o.web || undefined,
  });
}

function clean(values) {
  return Object.fromEntries(Object.entries(values).filter(([, v]) => v !== undefined && v !== null && !(Array.isArray(v) && !v.length)));
}

function parseEvent(block) {
  let event = null;
  const data = [];
  for (const line of block.split("\n")) {
    if (line.startsWith("event: ")) event = line.slice(7);
    else if (line.startsWith("data: ")) data.push(line.slice(6));
  }
  return event ? { event, data: JSON.parse(data.join("\n") || "{}") } : null;
}

async function toError(r) {
  let body = {};
  try {
    body = await r.json();
  } catch {
    // réponse sans corps JSON
  }
  const retry = Number.parseInt(r.headers.get("retry-after") ?? "", 10);
  return new RagoriaError(r.status, body.code ?? "error", body.title ?? `erreur ${r.status}`, Number.isNaN(retry) ? null : retry);
}
