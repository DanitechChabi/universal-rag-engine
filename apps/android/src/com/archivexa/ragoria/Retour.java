// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
package com.archivexa.ragoria;

import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Accord donné dans le navigateur du téléphone (ADR-0096) : « ragoria://connexion?etat=…&billet=… ».
 *
 * <p>Seuls deux champs, d'un format strict, sont repris ; l'adresse du serveur n'est jamais prise dans le lien. Un
 * lien fabriqué par une autre application n'aboutit à rien : le serveur exige le cookie posé au départ, que seule
 * l'application possède.
 */
final class Retour {
    private static final Pattern LIEN = Pattern.compile(
            "ragoria://connexion/?\\?etat=([A-Za-z0-9_-]{16,200})&(?:billet=([A-Za-z0-9_-]{16,8000})|erreur=(refus|administrateur))");

    private Retour() {}

    /** Page du serveur à ouvrir, ou {@code null} si le lien n'est pas un retour d'accord. */
    static String chemin(String lien) {
        if (lien == null || lien.length() > 9000) return null;
        Matcher m = LIEN.matcher(lien);
        if (!m.matches()) return null;
        String suite = m.group(2) != null ? "&billet=" + m.group(2) : "&erreur=" + m.group(3);
        return "/api/v1/connexion/retour?etat=" + m.group(1) + suite;
    }
}
