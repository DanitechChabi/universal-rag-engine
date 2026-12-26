// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
package com.archivexa.ragoria;

import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.URI;
import java.net.URISyntaxException;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;

/**
 * Annonce d'une nouvelle version de l'application (ADR-0052), lue dans le fichier version.json du
 * site. Classe sans dépendance Android : ses règles sont testées sur la machine Java ordinaire.
 * Fermé par défaut : une annonce qui ne respecte pas une seule règle est ignorée.
 */
final class Annonce {
    /** Plafond de taille d'une mise à jour : protège le stockage et le forfait de données. */
    static final long TAILLE_MAX = 200L * 1000 * 1000;
    static final int NOTES_MAX = 8;
    static final int NOTE_LONGUEUR_MAX = 200;

    final String version;
    final int code;
    final String url;
    final long taille;
    final String sha256;
    final List<String> notes;

    private Annonce(String version, int code, String url, long taille, String sha256, List<String> notes) {
        this.version = version;
        this.code = code;
        this.url = url;
        this.taille = taille;
        this.sha256 = sha256;
        this.notes = notes;
    }

    static final class Refus extends Exception {
        private static final long serialVersionUID = 1L;

        Refus(String message) {
            super(message);
        }
    }

    /** Contrôle chaque champ ; Refus au premier écart. */
    static Annonce valider(String version, int code, String url, long taille, String sha256, List<String> notes) throws Refus {
        if (version == null || !version.matches("\\d{1,3}(\\.\\d{1,3}){1,2}")) throw new Refus("numéro de version invalide");
        if (code <= 0) throw new Refus("code de version invalide");
        if (!adresseAutorisee(url)) throw new Refus("adresse de téléchargement non autorisée");
        if (taille <= 0 || taille > TAILLE_MAX) throw new Refus("taille invalide");
        if (sha256 == null || !sha256.matches("[0-9a-f]{64}")) throw new Refus("empreinte invalide");
        List<String> propres = new ArrayList<>();
        if (notes != null) {
            for (String n : notes) {
                if (n == null) continue;
                String t = n.replaceAll("\\s+", " ").trim();
                if (t.isEmpty()) continue;
                if (t.length() > NOTE_LONGUEUR_MAX) t = t.substring(0, NOTE_LONGUEUR_MAX - 1).trim() + "…";
                propres.add(t);
                if (propres.size() == NOTES_MAX) break;
            }
        }
        return new Annonce(version, code, url, taille, sha256, Collections.unmodifiableList(propres));
    }

    /**
     * Seules deux origines peuvent servir l'application : le site Ragoria et l'espace public de
     * fichiers Vercel du projet. Toujours en https, sans identifiant ni port particulier.
     */
    static boolean adresseAutorisee(String url) {
        if (url == null || url.length() > 500) return false;
        URI u;
        try {
            u = new URI(url);
        } catch (URISyntaxException e) {
            return false;
        }
        if (!"https".equals(u.getScheme()) || u.getRawUserInfo() != null || u.getHost() == null) return false;
        if (u.getPort() != -1 && u.getPort() != 443) return false;
        String h = u.getHost().toLowerCase(Locale.ROOT);
        boolean hote = h.equals("ragoria.vercel.app") || (h.endsWith(".public.blob.vercel-storage.com") && h.indexOf('.') == h.length() - ".public.blob.vercel-storage.com".length());
        String chemin = u.getPath() == null ? "" : u.getPath().toLowerCase(Locale.ROOT);
        return hote && chemin.endsWith(".apk") && !chemin.contains("..");
    }

    boolean plusRecenteQue(long codeActuel) {
        return code > codeActuel;
    }

    /** Taille lisible : « 850 Ko », « 4,2 Mo », « 73 Mo » (1 Mo = 1 000 000 octets, comme Android). */
    static String taille(long octets) {
        if (octets < 1_000_000) return Math.max(1, Math.round(octets / 1000.0)) + " Ko";
        double mo = octets / 1_000_000.0;
        if (mo < 10) return String.format(Locale.FRANCE, "%.1f Mo", mo);
        return Math.round(mo) + " Mo";
    }

    /** « 12,4 Mo sur 73 Mo · 17 % ». */
    static String progression(long recu, long total) {
        int pc = total > 0 ? (int) Math.min(100, recu * 100 / total) : 0;
        return taille(recu) + " sur " + taille(total) + " · " + pc + " %";
    }

    static String hex(byte[] b) {
        StringBuilder s = new StringBuilder(b.length * 2);
        for (byte x : b) s.append(String.format(Locale.ROOT, "%02x", x & 0xff));
        return s.toString();
    }

    static String sha256(File f) throws IOException {
        MessageDigest md;
        try {
            md = MessageDigest.getInstance("SHA-256");
        } catch (NoSuchAlgorithmException e) {
            throw new IOException(e);
        }
        byte[] tampon = new byte[64 * 1024];
        try (InputStream in = new FileInputStream(f)) {
            int n;
            while ((n = in.read(tampon)) > 0) md.update(tampon, 0, n);
        }
        return hex(md.digest());
    }
}
