// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
package com.archivexa.ragoria;

/**
 * Traitement d'une photo de document (ADR-0051), en Java pur : aucune dépendance à Android, pour
 * être testé sur la JVM. Les images sont des tableaux de pixels ARGB (comme Bitmap.getPixels).
 *
 * - {@link #detecter} : coins de la feuille (seuil d'Otsu, plus grande zone claire, points extrêmes) ;
 * - {@link #taille} : dimensions de la page redressée ;
 * - {@link #document} : fond blanchi et ombres effacées, couleurs des cachets et signatures gardées ;
 * - {@link #noirBlanc} : texte noir sur blanc.
 */
public final class Feuille {
    private Feuille() {}

    /** Luminance 0..255 de chaque pixel. */
    static int[] gris(int[] argb) {
        int[] g = new int[argb.length];
        for (int i = 0; i < argb.length; i++) {
            int p = argb[i];
            g[i] = (((p >> 16) & 0xff) * 77 + ((p >> 8) & 0xff) * 150 + (p & 0xff) * 29) >> 8;
        }
        return g;
    }

    /** Seuil d'Otsu : sépare au mieux deux populations (feuille claire, fond plus sombre). */
    static int otsu(int[] g) {
        int[] histo = new int[256];
        for (int v : g) histo[v]++;
        long total = g.length;
        double somme = 0;
        for (int i = 0; i < 256; i++) somme += (double) i * histo[i];
        double sommeB = 0;
        long poidsB = 0;
        double meilleur = -1;
        int seuil = 128;
        for (int t = 0; t < 256; t++) {
            poidsB += histo[t];
            if (poidsB == 0) continue;
            long poidsF = total - poidsB;
            if (poidsF == 0) break;
            sommeB += (double) t * histo[t];
            double mB = sommeB / poidsB;
            double mF = (somme - sommeB) / poidsF;
            double entre = (double) poidsB * poidsF * (mB - mF) * (mB - mF);
            if (entre > meilleur) {
                meilleur = entre;
                seuil = t;
            }
        }
        return seuil;
    }

    /** Flou 3×3 (moyenne), pour que le grain de la photo ne morcelle pas la feuille. */
    static int[] flou(int[] g, int w, int h) {
        int[] o = new int[g.length];
        for (int y = 0; y < h; y++) {
            for (int x = 0; x < w; x++) {
                int s = 0, n = 0;
                for (int dy = -1; dy <= 1; dy++) {
                    int yy = y + dy;
                    if (yy < 0 || yy >= h) continue;
                    for (int dx = -1; dx <= 1; dx++) {
                        int xx = x + dx;
                        if (xx < 0 || xx >= w) continue;
                        s += g[yy * w + xx];
                        n++;
                    }
                }
                o[y * w + x] = s / n;
            }
        }
        return o;
    }

    /**
     * Coins de la feuille dans l'ordre haut-gauche, haut-droite, bas-droite, bas-gauche
     * ({x0,y0,x1,y1,x2,y2,x3,y3}), ou null si aucune feuille nette n'est trouvée (l'appelant garde
     * alors toute la photo). Prévu pour une image réduite (environ 400 px de côté).
     */
    public static float[] detecter(int[] argb, int w, int h) {
        if (w < 16 || h < 16 || argb.length != w * h) return null;
        int[] g = flou(gris(argb), w, h);
        int seuil = otsu(g);
        // Contraste trop faible : pas de feuille distincte du fond.
        long clair = 0, sombre = 0;
        int nc = 0, ns = 0;
        for (int v : g) {
            if (v > seuil) {
                clair += v;
                nc++;
            } else {
                sombre += v;
                ns++;
            }
        }
        if (nc == 0 || ns == 0 || clair / nc - sombre / ns < 30) return null;

        // Plus grande zone claire d'un seul tenant (voisinage 4), parcourue sans récursion.
        int[] zone = new int[w * h];
        int[] pile = new int[w * h];
        int meilleure = 0, tailleMax = 0, id = 0;
        for (int depart = 0; depart < g.length; depart++) {
            if (g[depart] <= seuil || zone[depart] != 0) continue;
            id++;
            int taille = 0, haut = 0;
            pile[haut++] = depart;
            zone[depart] = id;
            while (haut > 0) {
                int p = pile[--haut];
                taille++;
                int x = p % w, y = p / w;
                if (x > 0 && zone[p - 1] == 0 && g[p - 1] > seuil) { zone[p - 1] = id; pile[haut++] = p - 1; }
                if (x < w - 1 && zone[p + 1] == 0 && g[p + 1] > seuil) { zone[p + 1] = id; pile[haut++] = p + 1; }
                if (y > 0 && zone[p - w] == 0 && g[p - w] > seuil) { zone[p - w] = id; pile[haut++] = p - w; }
                if (y < h - 1 && zone[p + w] == 0 && g[p + w] > seuil) { zone[p + w] = id; pile[haut++] = p + w; }
            }
            if (taille > tailleMax) {
                tailleMax = taille;
                meilleure = id;
            }
        }
        double part = (double) tailleMax / (w * h);
        if (part < 0.12) return null; // trop petit : sans doute un reflet, pas la feuille

        // Points extrêmes : haut-gauche = min(x+y), bas-droite = max(x+y), haut-droite = max(x−y),
        // bas-gauche = min(x−y). Exact pour un quadrilatère convexe incliné de moins de 45°.
        int hg = -1, hd = -1, bd = -1, bg = -1;
        int minS = Integer.MAX_VALUE, maxS = Integer.MIN_VALUE, minD = Integer.MAX_VALUE, maxD = Integer.MIN_VALUE;
        for (int p = 0; p < zone.length; p++) {
            if (zone[p] != meilleure) continue;
            int x = p % w, y = p / w;
            int s = x + y, d = x - y;
            if (s < minS) { minS = s; hg = p; }
            if (s > maxS) { maxS = s; bd = p; }
            if (d > maxD) { maxD = d; hd = p; }
            if (d < minD) { minD = d; bg = p; }
        }
        float[] c = {hg % w, hg / w, hd % w, hd / w, bd % w, bd / w, bg % w, bg / w};
        if (aire(c) < 0.12 * w * h || !convexe(c)) return null;
        return c;
    }

    /** Aire du quadrilatère (formule du lacet). */
    static double aire(float[] c) {
        double a = 0;
        for (int i = 0; i < 4; i++) {
            int j = (i + 1) % 4;
            a += (double) c[2 * i] * c[2 * j + 1] - (double) c[2 * j] * c[2 * i + 1];
        }
        return Math.abs(a) / 2;
    }

    /** Les quatre coins tournent tous dans le même sens : quadrilatère convexe, non croisé. */
    public static boolean convexe(float[] c) {
        int signe = 0;
        for (int i = 0; i < 4; i++) {
            float ax = c[2 * ((i + 1) % 4)] - c[2 * i], ay = c[2 * ((i + 1) % 4) + 1] - c[2 * i + 1];
            float bx = c[2 * ((i + 2) % 4)] - c[2 * ((i + 1) % 4)], by = c[2 * ((i + 2) % 4) + 1] - c[2 * ((i + 1) % 4) + 1];
            float z = ax * by - ay * bx;
            int s = z > 0 ? 1 : z < 0 ? -1 : 0;
            if (s == 0) return false;
            if (signe == 0) signe = s;
            else if (s != signe) return false;
        }
        return true;
    }

    private static double distance(float[] c, int i, int j) {
        return Math.hypot(c[2 * i] - c[2 * j], c[2 * i + 1] - c[2 * j + 1]);
    }

    /**
     * Largeur et hauteur de la page redressée : moyenne des côtés opposés, le grand côté ramené à
     * {@code max} pixels au plus (assez pour l'OCR, léger à envoyer).
     */
    public static int[] taille(float[] c, int max) {
        double l = (distance(c, 0, 1) + distance(c, 3, 2)) / 2;
        double h = (distance(c, 0, 3) + distance(c, 1, 2)) / 2;
        double k = Math.min(1, max / Math.max(l, h));
        return new int[] {Math.max(1, (int) Math.round(l * k)), Math.max(1, (int) Math.round(h * k))};
    }

    /**
     * Fond de la page : par blocs, la valeur claire dominante (90e centile), lissée puis interpolée.
     * Une ombre ou un éclairage inégal font varier ce fond ; le texte, sombre et fin, n'y compte pas.
     */
    static int[] fond(int[] g, int w, int h) {
        int bloc = Math.max(8, Math.max(w, h) / 40);
        int bw = (w + bloc - 1) / bloc, bh = (h + bloc - 1) / bloc;
        int[] b = new int[bw * bh];
        int[] histo = new int[256];
        for (int by = 0; by < bh; by++) {
            for (int bx = 0; bx < bw; bx++) {
                java.util.Arrays.fill(histo, 0);
                int n = 0;
                for (int y = by * bloc; y < Math.min(h, (by + 1) * bloc); y++) {
                    for (int x = bx * bloc; x < Math.min(w, (bx + 1) * bloc); x++) {
                        histo[g[y * w + x]]++;
                        n++;
                    }
                }
                int cible = (int) (n * 0.9), cumul = 0, v = 255;
                for (int i = 0; i < 256; i++) {
                    cumul += histo[i];
                    if (cumul >= cible) {
                        v = i;
                        break;
                    }
                }
                b[by * bw + bx] = v;
            }
        }
        // Lissage 3×3 des blocs : un bloc couvert de texte dense ne doit pas créer de tache.
        int[] l = new int[b.length];
        for (int y = 0; y < bh; y++) {
            for (int x = 0; x < bw; x++) {
                int s = 0, n = 0, m = 0;
                for (int dy = -1; dy <= 1; dy++) {
                    for (int dx = -1; dx <= 1; dx++) {
                        int yy = y + dy, xx = x + dx;
                        if (yy < 0 || yy >= bh || xx < 0 || xx >= bw) continue;
                        int v = b[yy * bw + xx];
                        s += v;
                        n++;
                        m = Math.max(m, v);
                    }
                }
                l[y * bw + x] = Math.max(b[y * bw + x], (s / n + m) / 2);
            }
        }
        // Interpolation bilinéaire aux dimensions de l'image.
        int[] o = new int[w * h];
        for (int y = 0; y < h; y++) {
            float fy = Math.max(0, Math.min(bh - 1, (y + 0.5f) / bloc - 0.5f));
            int y0 = (int) fy, y1 = Math.min(bh - 1, y0 + 1);
            float ty = fy - y0;
            for (int x = 0; x < w; x++) {
                float fx = Math.max(0, Math.min(bw - 1, (x + 0.5f) / bloc - 0.5f));
                int x0 = (int) fx, x1 = Math.min(bw - 1, x0 + 1);
                float tx = fx - x0;
                float hautV = l[y0 * bw + x0] * (1 - tx) + l[y0 * bw + x1] * tx;
                float basV = l[y1 * bw + x0] * (1 - tx) + l[y1 * bw + x1] * tx;
                o[y * w + x] = Math.max(1, Math.round(hautV * (1 - ty) + basV * ty));
            }
        }
        return o;
    }

    private static int borne(float v) {
        return v < 0 ? 0 : v > 255 ? 255 : (int) v;
    }

    /**
     * « Document » : chaque canal est divisé par le fond estimé (le papier devient blanc, l'ombre
     * disparaît), puis le contraste est relevé. Les couleurs (cachet, signature, surligneur) restent.
     */
    public static void document(int[] argb, int w, int h) {
        int[] f = fond(gris(argb), w, h);
        for (int i = 0; i < argb.length; i++) {
            int p = argb[i];
            float k = 255f / f[i];
            int r = courbe(((p >> 16) & 0xff) * k), v = courbe(((p >> 8) & 0xff) * k), b = courbe((p & 0xff) * k);
            argb[i] = 0xff000000 | (r << 16) | (v << 8) | b;
        }
    }

    /** Papier franchement blanc au-dessus de 225, encre renforcée en dessous. */
    private static int courbe(float v) {
        if (v >= 225) return 255;
        return borne((v - 30) * 255f / 195f);
    }

    /** « Noir et blanc » : fond corrigé puis seuil fixe ; idéal pour les textes tapés. */
    public static void noirBlanc(int[] argb, int w, int h) {
        document(argb, w, h);
        int[] g = gris(argb);
        for (int i = 0; i < argb.length; i++) argb[i] = g[i] > 170 ? 0xffffffff : 0xff000000;
    }
}
