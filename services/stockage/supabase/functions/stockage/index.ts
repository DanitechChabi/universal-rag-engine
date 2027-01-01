// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Fonction Supabase « stockage » (ADR-0102) : branche la porte d'entrée (service.js) sur la base du projet.
// Déployée sans la vérification de jeton de Supabase (verify_jwt = false) : c'est service.js qui vérifie l'identité.
import postgres from "npm:postgres@3.4.7";
import { creerService } from "./service.js";

const sql = postgres(Deno.env.get("SUPABASE_DB_URL")!, { prepare: false, max: 2, idle_timeout: 20, connect_timeout: 10 });

Deno.serve(creerService({
  // Identifiants publics de Vercel (ce ne sont pas des secrets) : l'équipe Archivexa et ses deux projets.
  equipe: { id: "team_JaiynUp49wj9xbS1dMK1CcbT", slug: "archivexa" },
  projets: { prj_ydCDR2azAS2dcb0SJXT4Zuh08KAx: "site", prj_sY4HlAd2fcfUJVfJIXLZqM2nFbki: "passerelle" },
  executer: async (espace: string, operations: unknown) =>
    (await sql`select rangement.traiter(${espace}, ${sql.json(operations as never)}) as r`)[0].r,
}));
