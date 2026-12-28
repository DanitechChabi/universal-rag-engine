// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
package com.archivexa.ragoria;

import android.content.ContentResolver;
import android.content.Context;
import android.content.Intent;
import android.database.Cursor;
import android.net.Uri;
import android.provider.OpenableColumns;
import android.webkit.WebResourceResponse;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayInputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileNotFoundException;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * « Partager vers Ragoria » : ce qu'une autre application envoie (texte, PDF, photos…) est copié
 * dans le dossier privé de l'application, puis servi à la page « /partager » du serveur sous
 * /__android/partage/… — sans jamais quitter le téléphone avant que l'utilisateur choisisse quoi en faire.
 */
final class Partage {
    static final String PREFIXE = "/__android/partage/";
    /** PDF produits par le scanner (ADR-0051), remis à « Mes documents » par la même voie. */
    static final String PREFIXE_SCAN = "/__android/scan/";
    private static final long MAX_FICHIER = 64L * 1024 * 1024;

    private static final class Element {
        final File fichier;
        final String nom;
        final String type;

        Element(File fichier, String nom, String type) {
            this.fichier = fichier;
            this.nom = nom;
            this.type = type;
        }
    }

    private final List<Element> elements = new ArrayList<>();
    private final List<Element> scans = new ArrayList<>();

    /** Enregistre un PDF scanné ; renvoie son adresse interne. */
    synchronized String ajouterScan(File fichier, String nom) {
        scans.add(new Element(fichier, nom, "application/pdf"));
        return PREFIXE_SCAN + (scans.size() - 1);
    }
    private String titre = "";
    private String texte = "";
    private boolean present;

    synchronized boolean present() {
        return present;
    }

    static boolean estPartage(Intent i) {
        if (i == null) return false;
        String a = i.getAction();
        return Intent.ACTION_SEND.equals(a) || Intent.ACTION_SEND_MULTIPLE.equals(a);
    }

    private static File dossier(Context c) {
        File d = new File(c.getCacheDir(), "partage");
        //noinspection ResultOfMethodCallIgnored
        d.mkdirs();
        return d;
    }

    synchronized void vider(Context c) {
        elements.clear();
        titre = "";
        texte = "";
        present = false;
        File[] anciens = dossier(c).listFiles();
        if (anciens != null) for (File f : anciens) //noinspection ResultOfMethodCallIgnored
            f.delete();
    }

    /** Copie le contenu partagé (les droits de lecture donnés par l'autre application sont temporaires). */
    @SuppressWarnings("deprecation")
    synchronized void prendre(Context c, Intent i) {
        vider(c);
        CharSequence t = i.getCharSequenceExtra(Intent.EXTRA_TEXT);
        String sujet = i.getStringExtra(Intent.EXTRA_SUBJECT);
        texte = t == null ? "" : t.toString();
        titre = sujet == null ? "" : sujet;
        List<Uri> uris = new ArrayList<>();
        if (Intent.ACTION_SEND_MULTIPLE.equals(i.getAction())) {
            ArrayList<Uri> l = i.getParcelableArrayListExtra(Intent.EXTRA_STREAM);
            if (l != null) uris.addAll(l);
        } else {
            Uri u = i.getParcelableExtra(Intent.EXTRA_STREAM);
            if (u != null) uris.add(u);
        }
        ContentResolver cr = c.getContentResolver();
        int n = 0;
        for (Uri u : uris) {
            if (u == null || !"content".equals(u.getScheme())) continue; // jamais de file:// d'une autre application
            if (FichiersProvider.AUTORITE.equals(u.getAuthority())) continue; // ni nos propres photos, désignées par une autre
            String nom = nom(cr, u);
            String type = cr.getType(u);
            if (type == null) type = i.getType() != null && !i.getType().contains("*") ? i.getType() : "application/octet-stream";
            File dest = new File(dossier(c), "f" + (n++));
            if (copier(cr, u, dest)) elements.add(new Element(dest, nom, type));
            else //noinspection ResultOfMethodCallIgnored
                dest.delete();
        }
        present = !texte.isEmpty() || !elements.isEmpty();
    }

    private static String nom(ContentResolver cr, Uri u) {
        String nom = null;
        try (Cursor k = cr.query(u, new String[] {OpenableColumns.DISPLAY_NAME}, null, null, null)) {
            if (k != null && k.moveToFirst()) nom = k.getString(0);
        } catch (RuntimeException ignore) {
            // nom inconnu : valeur par défaut
        }
        if (nom == null || nom.trim().isEmpty()) nom = u.getLastPathSegment();
        if (nom == null || nom.trim().isEmpty()) nom = "document";
        return nom.replaceAll("[\\\\/:*?\"<>|\\p{Cntrl}]", "_").trim();
    }

    private static boolean copier(ContentResolver cr, Uri u, File dest) {
        try (InputStream in = cr.openInputStream(u); OutputStream out = new FileOutputStream(dest)) {
            if (in == null) return false;
            byte[] b = new byte[64 * 1024];
            long total = 0;
            int r;
            while ((r = in.read(b)) > 0) {
                total += r;
                if (total > MAX_FICHIER) return false;
                out.write(b, 0, r);
            }
            return total > 0;
        } catch (IOException | SecurityException e) {
            return false;
        }
    }

    /** Réponses aux requêtes de la page /partager ; null si le chemin n'est pas le nôtre. */
    synchronized WebResourceResponse repondre(Context c, String chemin) {
        if (chemin != null && chemin.startsWith(PREFIXE_SCAN)) {
            try {
                int k = Integer.parseInt(chemin.substring(PREFIXE_SCAN.length()));
                if (k >= 0 && k < scans.size() && scans.get(k).fichier.isFile()) {
                    return reponse(200, "application/pdf", new FileInputStream(scans.get(k).fichier));
                }
            } catch (NumberFormatException | FileNotFoundException ignore) {
                // introuvable
            }
            return reponse(404, "text/plain", new ByteArrayInputStream(new byte[0]));
        }
        if (chemin == null || !chemin.startsWith(PREFIXE)) return null;
        String reste = chemin.substring(PREFIXE.length());
        if ("meta".equals(reste)) {
            if (!present) return reponse(404, "application/json", new ByteArrayInputStream("{}".getBytes(StandardCharsets.UTF_8)));
            try {
                JSONObject o = new JSONObject();
                o.put("title", titre);
                o.put("text", texte);
                o.put("url", "");
                JSONArray fichiers = new JSONArray();
                for (int k = 0; k < elements.size(); k++) {
                    Element e = elements.get(k);
                    fichiers.put(new JSONObject().put("id", PREFIXE + k).put("name", e.nom).put("type", e.type).put("size", e.fichier.length()));
                }
                o.put("files", fichiers);
                return reponse(200, "application/json", new ByteArrayInputStream(o.toString().getBytes(StandardCharsets.UTF_8)));
            } catch (JSONException e) {
                return reponse(500, "application/json", new ByteArrayInputStream("{}".getBytes(StandardCharsets.UTF_8)));
            }
        }
        if ("vider".equals(reste)) {
            vider(c);
            return reponse(204, "text/plain", new ByteArrayInputStream(new byte[0]));
        }
        try {
            int k = Integer.parseInt(reste);
            if (k >= 0 && k < elements.size()) {
                Element e = elements.get(k);
                return reponse(200, e.type, new FileInputStream(e.fichier));
            }
        } catch (NumberFormatException | FileNotFoundException ignore) {
            // introuvable
        }
        return reponse(404, "text/plain", new ByteArrayInputStream(new byte[0]));
    }

    private static WebResourceResponse reponse(int code, String type, InputStream corps) {
        Map<String, String> h = new HashMap<>();
        h.put("Cache-Control", "no-store");
        h.put("X-Content-Type-Options", "nosniff");
        String raison = code == 200 ? "OK" : code == 204 ? "No Content" : code == 404 ? "Not Found" : "Error";
        return new WebResourceResponse(type, "utf-8", code, raison, h, corps);
    }
}
