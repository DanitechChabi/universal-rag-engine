// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
package com.archivexa.ragoria;

import java.io.IOException;
import java.io.InputStream;
import java.net.SocketTimeoutException;
import java.net.URI;
import java.net.URISyntaxException;
import java.net.URL;
import java.net.UnknownHostException;
import java.nio.charset.StandardCharsets;
import java.util.Locale;

import javax.net.ssl.HttpsURLConnection;
import javax.net.ssl.SSLException;

/** Adresse du serveur Ragoria : mise en forme, puis vérification avant de l'enregistrer (Java pur, testé hors Android). */
final class Serveur {
    private Serveur() {}

    /** Erreur montrée telle quelle à l'utilisateur. */
    static final class Refus extends Exception {
        private static final long serialVersionUID = 1L;

        Refus(String message) {
            super(message);
        }
    }

    /**
     * « ragoria.cabinet.bj », « https://ragoria.cabinet.bj/connexion »… → « https://ragoria.cabinet.bj ».
     * Seule l'origine est gardée ; le HTTP non chiffré est refusé.
     */
    static String origine(String saisie) throws Refus {
        String s = saisie == null ? "" : saisie.trim();
        if (s.isEmpty()) throw new Refus("Saisissez l'adresse de votre serveur Ragoria.");
        if (s.regionMatches(true, 0, "http://", 0, 7)) {
            throw new Refus("Connexion non chiffrée refusée : utilisez une adresse qui commence par https://");
        }
        if (!s.regionMatches(true, 0, "https://", 0, 8)) s = "https://" + s;
        URI u;
        try {
            u = new URI(s.replace(" ", "%20"));
        } catch (URISyntaxException e) {
            throw new Refus("Cette adresse n'est pas valide.");
        }
        String hote = u.getHost();
        if (hote == null || hote.isEmpty() || !hote.matches("[A-Za-z0-9.-]+") || hote.startsWith(".") || hote.endsWith(".")) {
            throw new Refus("Cette adresse n'est pas valide.");
        }
        int port = u.getPort();
        return "https://" + hote.toLowerCase(Locale.ROOT) + (port > 0 && port != 443 ? ":" + port : "");
    }

    /** Le serveur répond-il, et est-ce bien Ragoria ? (route publique /api/v1/admin/health). */
    static void verifier(String origine) throws Refus {
        HttpsURLConnection c = null;
        try {
            c = (HttpsURLConnection) new URL(origine + "/api/v1/admin/health").openConnection();
            c.setConnectTimeout(8000);
            c.setReadTimeout(8000);
            c.setInstanceFollowRedirects(false);
            c.setRequestProperty("Accept", "application/json");
            int code = c.getResponseCode();
            if (code < 200 || code >= 300) throw new Refus("Ce serveur ne semble pas être un serveur Ragoria (réponse " + code + ").");
            byte[] lu = new byte[4096];
            int n = 0;
            try (InputStream in = c.getInputStream()) {
                int r;
                while (n < lu.length && (r = in.read(lu, n, lu.length - n)) > 0) n += r;
            }
            String corps = new String(lu, 0, n, StandardCharsets.UTF_8);
            if (!corps.contains("\"status\"") || !corps.contains("\"services\"")) {
                throw new Refus("Ce serveur ne semble pas être un serveur Ragoria.");
            }
        } catch (UnknownHostException e) {
            throw new Refus("Adresse introuvable. Vérifiez l'orthographe et votre connexion internet.");
        } catch (SSLException e) {
            throw new Refus("Le certificat de sécurité de ce serveur n'est pas reconnu par le téléphone.");
        } catch (SocketTimeoutException e) {
            throw new Refus("Le serveur ne répond pas. Réessayez dans un instant.");
        } catch (IOException | ClassCastException e) {
            throw new Refus("Impossible de joindre ce serveur. Vérifiez votre connexion internet.");
        } finally {
            if (c != null) c.disconnect();
        }
    }
}
