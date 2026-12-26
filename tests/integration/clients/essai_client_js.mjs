// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Essai du client JavaScript contre un serveur de test (lancé par test_client_javascript).
import { Ragoria, RagoriaError } from "../../../clients/javascript/ragoria.mjs";

const [base, key] = process.argv.slice(2);
const rg = new Ragoria(base, key);
const out = {};
out.organization = (await rg.me()).organization;
const a = await rg.ask("Combien de jours de congés annuels ?");
out.title = a.citations[0]?.title;
out.quota = "x-quota-remaining" in rg.lastQuota;
out.follow = (await rg.ask("Et pour un salarié ?", { conversationId: a.conversation_id })).conversation_id === a.conversation_id;
const events = [];
for await (const e of rg.askStream("Congés annuels ?")) events.push(e.event);
out.events = events;
out.search = (await rg.search("demande d'achat", { limit: 2 }))[0]?.title;
const titles = [];
for await (const d of rg.documents({ pageSize: 1 })) titles.push(d.title);
out.documents = titles.sort();
const file = await rg.download(a.citations[0].document_id);
out.download = new TextDecoder().decode(file.bytes).includes("trente jours");
try {
  await rg.document("00000000-0000-4000-8000-000000000000");
} catch (e) {
  out.notFound = e instanceof RagoriaError ? e.code : String(e);
}
console.log(JSON.stringify(out));
