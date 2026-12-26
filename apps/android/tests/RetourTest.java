// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
package com.archivexa.ragoria;

/** Contrôles du retour d'accord (ADR-0096), exécutés par build.sh. */
public final class RetourTest {
    private static int echecs;

    private static void verifier(boolean ok, String quoi) {
        if (ok) System.out.println("ok    " + quoi);
        else {
            echecs++;
            System.err.println("ÉCHEC " + quoi);
        }
    }

    public static void main(String[] args) {
        String e = "etat-0123456789_abcdef";
        String b = "Z".repeat(1200) + "-_";
        verifier(("/api/v1/connexion/retour?etat=" + e + "&billet=" + b).equals(Retour.chemin("ragoria://connexion?etat=" + e + "&billet=" + b)), "billet rendu au serveur");
        verifier(("/api/v1/connexion/retour?etat=" + e + "&erreur=refus").equals(Retour.chemin("ragoria://connexion?etat=" + e + "&erreur=refus")), "refus rendu au serveur");
        for (String non : new String[] {
            null, "", "ragoria://serveur", "ragoria://connexion", "ragoria://connexion?etat=" + e,
            "ragoria://connexion?etat=court&billet=" + b,
            "ragoria://connexion?etat=" + e + "&billet=" + b + "&retour=https://piege.test",
            "ragoria://connexion?etat=" + e + "&billet=" + b + "#@piege.test",
            "ragoria://connexion?etat=" + e + "%26x&billet=" + b,
            "ragoria://connexion?etat=" + e + "&erreur=autre",
            "ragoria://connexion/../?etat=" + e + "&billet=" + b,
            "https://piege.test/connexion?etat=" + e + "&billet=" + b,
            "ragoria://connexion?etat=" + e + "&billet=" + "Z".repeat(9000),
        }) verifier(Retour.chemin(non) == null, "refusé : " + (non == null ? "rien" : non.substring(0, Math.min(70, non.length()))));
        if (echecs > 0) System.exit(1);
    }
}
