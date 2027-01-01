// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
package com.archivexa.ragoria;

/** Contrôles de Serveur, exécutés par build.sh sur la machine Java ordinaire (pas d'émulateur requis). */
public final class ServeurTest {
    private static int echecs;

    private static void egal(String attendu, String saisie) {
        try {
            String obtenu = Serveur.origine(saisie);
            if (!attendu.equals(obtenu)) fail(saisie + " → " + obtenu + " (attendu " + attendu + ")");
        } catch (Serveur.Refus r) {
            fail(saisie + " refusé : " + r.getMessage());
        }
    }

    private static void refuse(String saisie, String extrait) {
        try {
            fail(saisie + " accepté : " + Serveur.origine(saisie));
        } catch (Serveur.Refus r) {
            if (!r.getMessage().contains(extrait)) fail(saisie + " : message « " + r.getMessage() + " »");
        }
    }

    private static void fail(String m) {
        echecs++;
        System.err.println("ÉCHEC " + m);
    }

    public static void main(String[] args) {
        egal("https://ragoria.cabinet.bj", "ragoria.cabinet.bj");
        egal("https://ragoria.cabinet.bj", "  https://Ragoria.Cabinet.BJ/connexion?x=1  ");
        egal("https://ragoria.cabinet.bj", "HTTPS://ragoria.cabinet.bj:443/");
        egal("https://serveur.local:8443", "serveur.local:8443");
        refuse("", "Saisissez");
        refuse("http://ragoria.cabinet.bj", "non chiffrée");
        refuse("https://", "pas valide");
        refuse("ragoria cabinet", "pas valide");
        refuse("https://user@evil.example\\@x", "pas valide");
        if (args.length > 0) { // vérification en ligne : le serveur de démonstration, puis un site qui n'est pas Ragoria
            try {
                Serveur.verifier(args[0]);
            } catch (Serveur.Refus r) {
                fail(args[0] + " : " + r.getMessage());
            }
            try {
                Serveur.verifier("https://example.com");
                fail("example.com accepté comme serveur Ragoria");
            } catch (Serveur.Refus r) {
                System.out.println("example.com refusé : " + r.getMessage());
            }
        }
        if (echecs > 0) System.exit(1);
        System.out.println("Serveur : contrôles réussis");
    }
}
