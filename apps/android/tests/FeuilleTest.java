// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
package com.archivexa.ragoria;

/** Contrôles de Feuille (ADR-0051) sur des images synthétiques dont on connaît la réponse. */
public final class FeuilleTest {
    private static int echecs = 0;

    private static void verifier(boolean ok, String quoi) {
        System.out.println((ok ? "ok    " : "ÉCHEC ") + quoi);
        if (!ok) echecs++;
    }

    /** Point (x, y) dans le quadrilatère c (convexe, sens quelconque) ? */
    private static boolean dedans(float[] c, float x, float y) {
        int signe = 0;
        for (int i = 0; i < 4; i++) {
            int j = (i + 1) % 4;
            float z = (c[2 * j] - c[2 * i]) * (y - c[2 * i + 1]) - (c[2 * j + 1] - c[2 * i + 1]) * (x - c[2 * i]);
            int s = z > 0 ? 1 : z < 0 ? -1 : 0;
            if (s == 0) continue;
            if (signe == 0) signe = s;
            else if (s != signe) return false;
        }
        return true;
    }

    /** Photo simulée : table sombre et grenue, feuille claire inclinée, lignes de « texte ». */
    private static int[] photo(int w, int h, float[] coins, long graine) {
        java.util.Random r = new java.util.Random(graine);
        int[] img = new int[w * h];
        for (int y = 0; y < h; y++) {
            for (int x = 0; x < w; x++) {
                int v;
                if (dedans(coins, x + 0.5f, y + 0.5f)) {
                    v = 225 + r.nextInt(20);
                    if (y % 14 < 2 && x % 40 < 30) v = 60; // texte
                } else {
                    v = 70 + r.nextInt(40);
                }
                img[y * w + x] = 0xff000000 | (v << 16) | (v << 8) | v;
            }
        }
        return img;
    }

    private static double ecartMax(float[] a, float[] b) {
        double m = 0;
        for (int i = 0; i < 8; i++) m = Math.max(m, Math.abs(a[i] - b[i]));
        return m;
    }

    public static void main(String[] args) {
        // Feuille inclinée d'environ 8°.
        float[] vrai = {80, 40, 330, 70, 300, 360, 50, 330};
        float[] trouve = Feuille.detecter(photo(400, 400, vrai, 1), 400, 400);
        verifier(trouve != null, "feuille inclinée détectée");
        if (trouve != null) verifier(ecartMax(trouve, vrai) <= 4, "coins à 4 px près (écart " + ecartMax(trouve, vrai) + ")");

        // Feuille droite, cadrée serré.
        float[] droit = {20, 15, 280, 15, 280, 385, 20, 385};
        float[] t2 = Feuille.detecter(photo(300, 400, droit, 2), 300, 400);
        verifier(t2 != null && ecartMax(t2, droit) <= 4, "feuille droite : coins à 4 px près");

        // Image uniforme : aucune feuille, l'appelant garde toute la photo.
        int[] gris = new int[200 * 200];
        java.util.Arrays.fill(gris, 0xff808080);
        verifier(Feuille.detecter(gris, 200, 200) == null, "image uniforme : aucune feuille");

        // Petit reflet clair : ce n'est pas une feuille.
        float[] reflet = {180, 180, 220, 180, 220, 220, 180, 220};
        verifier(Feuille.detecter(photo(400, 400, reflet, 3), 400, 400) == null, "petit reflet ignoré");

        // Dimensions de la page redressée.
        int[] t = Feuille.taille(new float[] {0, 0, 1000, 0, 1000, 1414, 0, 1414}, 2000);
        verifier(t[0] == 1000 && t[1] == 1414, "taille A4 conservée");
        int[] t3 = Feuille.taille(new float[] {0, 0, 3000, 0, 3000, 4242, 0, 4242}, 2000);
        verifier(t3[1] == 2000 && Math.abs(t3[0] - 1414) <= 1, "grand côté ramené à 2000 px");

        verifier(Feuille.convexe(vrai), "quadrilatère convexe reconnu");
        verifier(!Feuille.convexe(new float[] {0, 0, 100, 100, 100, 0, 0, 100}), "quadrilatère croisé refusé");

        // « Document » : papier ombré (dégradé de 245 à 150) avec du texte à 40 % du fond.
        int w = 300, h = 200;
        int[] page = new int[w * h];
        for (int y = 0; y < h; y++) {
            for (int x = 0; x < w; x++) {
                int papier = 245 - x * 95 / w;
                int v = (y % 20 < 3 && x % 30 < 20) ? papier * 40 / 100 : papier;
                page[y * w + x] = 0xff000000 | (v << 16) | (v << 8) | v;
            }
        }
        Feuille.document(page, w, h);
        int[] g = Feuille.gris(page);
        int papierMin = 255, texteMax = 0;
        for (int y = 0; y < h; y++) {
            for (int x = 0; x < w; x++) {
                boolean texte = y % 20 < 3 && x % 30 < 20;
                int v = g[y * w + x];
                if (texte) texteMax = Math.max(texteMax, v);
                else if (y % 20 > 5 && y % 20 < 18) papierMin = Math.min(papierMin, v);
            }
        }
        verifier(papierMin >= 245, "ombre effacée : papier blanc partout (min " + papierMin + ")");
        verifier(texteMax <= 110, "texte resté sombre (max " + texteMax + ")");

        // Un cachet bleu garde sa couleur.
        int[] cachet = new int[64 * 64];
        java.util.Arrays.fill(cachet, 0xffe6e6e6);
        for (int i = 0; i < 300; i++) cachet[64 * 30 + i % 64] = 0xff2040c0;
        Feuille.document(cachet, 64, 64);
        int p = cachet[64 * 30 + 5];
        verifier((p & 0xff) > ((p >> 16) & 0xff) + 80, "cachet bleu conservé en couleur");

        // Noir et blanc : deux valeurs seulement.
        Feuille.noirBlanc(page, w, h);
        boolean binaire = true;
        for (int v : page) binaire &= v == 0xffffffff || v == 0xff000000;
        verifier(binaire, "noir et blanc : uniquement noir et blanc");

        if (echecs > 0) {
            System.out.println(echecs + " contrôle(s) en échec");
            System.exit(1);
        }
        System.out.println("Feuille : tous les contrôles passent");
    }
}
