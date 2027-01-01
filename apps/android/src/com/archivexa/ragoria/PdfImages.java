// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
package com.archivexa.ragoria;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.List;

/**
 * PDF d'images JPEG, une page par image, largeur A4 (595 pt) : secours du scanner (ADR-0051) quand la
 * reconnaissance du texte n'est pas disponible. Même construction que le scanner web (scan.ts).
 * Java pur, testé sur la JVM.
 */
final class PdfImages {
    private PdfImages() {}

    static final class Image {
        final File jpeg;
        final int largeur;
        final int hauteur;

        Image(File jpeg, int largeur, int hauteur) {
            this.jpeg = jpeg;
            this.largeur = largeur;
            this.hauteur = hauteur;
        }
    }

    private static final class Compteur extends OutputStream {
        private final OutputStream out;
        long n;

        Compteur(OutputStream out) {
            this.out = out;
        }

        @Override
        public void write(int b) throws IOException {
            out.write(b);
            n++;
        }

        @Override
        public void write(byte[] b, int o, int l) throws IOException {
            out.write(b, o, l);
            n += l;
        }

        void texte(String s) throws IOException {
            write(s.getBytes(StandardCharsets.ISO_8859_1));
        }
    }

    static void ecrire(List<Image> pages, File dest) throws IOException {
        int n = pages.size();
        int total = 3 + n * 3;
        long[] positions = new long[total];
        try (OutputStream f = new FileOutputStream(dest)) {
            Compteur o = new Compteur(f);
            o.texte("%PDF-1.4\n%âãÏÓ\n");
            positions[1] = o.n;
            o.texte("1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n");
            List<String> enfants = new ArrayList<>();
            for (int i = 0; i < n; i++) enfants.add((3 + i * 3) + " 0 R");
            positions[2] = o.n;
            o.texte("2 0 obj\n<< /Type /Pages /Kids [" + String.join(" ", enfants) + "] /Count " + n + " >>\nendobj\n");
            for (int i = 0; i < n; i++) {
                Image p = pages.get(i);
                int page = 3 + i * 3;
                int w = 595;
                int h = Math.round(595f * p.hauteur / p.largeur);
                positions[page] = o.n;
                o.texte(page + " 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 " + w + " " + h + "] /Resources << /XObject << /Im"
                        + i + " " + (page + 2) + " 0 R >> >> /Contents " + (page + 1) + " 0 R >>\nendobj\n");
                String dessin = "q " + w + " 0 0 " + h + " 0 0 cm /Im" + i + " Do Q";
                positions[page + 1] = o.n;
                o.texte((page + 1) + " 0 obj\n<< /Length " + dessin.length() + " >>\nstream\n" + dessin + "\nendstream\nendobj\n");
                byte[] jpeg = Files.readAllBytes(p.jpeg.toPath());
                positions[page + 2] = o.n;
                o.texte((page + 2) + " 0 obj\n<< /Type /XObject /Subtype /Image /Width " + p.largeur + " /Height " + p.hauteur
                        + " /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length " + jpeg.length + " >>\nstream\n");
                o.write(jpeg, 0, jpeg.length);
                o.texte("\nendstream\nendobj\n");
            }
            long xref = o.n;
            StringBuilder t = new StringBuilder("xref\n0 " + total + "\n0000000000 65535 f \n");
            for (int i = 1; i < total; i++) t.append(String.format(java.util.Locale.ROOT, "%010d 00000 n \n", positions[i]));
            o.texte(t.toString());
            o.texte("trailer\n<< /Size " + total + " /Root 1 0 R >>\nstartxref\n" + xref + "\n%%EOF\n");
        }
    }

    /**
     * Inscrit la résolution (points par pouce) dans l'en-tête JFIF d'un JPEG : le PDF de l'OCR prend
     * la taille de page qui en découle (A4 quand dpi = largeur / 8,27). Sans en-tête JFIF : rien.
     */
    static void resolution(byte[] jpeg, int dpi) {
        if (jpeg.length < 18 || (jpeg[0] & 0xff) != 0xFF || (jpeg[1] & 0xff) != 0xD8 || (jpeg[2] & 0xff) != 0xFF || (jpeg[3] & 0xff) != 0xE0) return;
        if (jpeg[6] != 'J' || jpeg[7] != 'F' || jpeg[8] != 'I' || jpeg[9] != 'F' || jpeg[10] != 0) return;
        jpeg[13] = 1; // unité : point par pouce
        jpeg[14] = (byte) (dpi >> 8);
        jpeg[15] = (byte) dpi;
        jpeg[16] = (byte) (dpi >> 8);
        jpeg[17] = (byte) dpi;
    }

    /** Résolution pour qu'une page de cette largeur fasse la largeur d'une feuille A4. */
    static int dpiA4(int largeur) {
        return Math.max(72, Math.min(1200, Math.round(largeur / 8.27f)));
    }
}
