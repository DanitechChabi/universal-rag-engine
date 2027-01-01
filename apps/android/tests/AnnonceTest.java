// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
package com.archivexa.ragoria;

import java.io.File;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;

/** Contrôles des annonces de mise à jour (ADR-0052), exécutés par build.sh. */
public final class AnnonceTest {
    private static int echecs;
    private static final String SHA = "773259b83cca96ad0e521b0a2205572bb76588a47e5e9d911be8f42ec564f443";
    private static final String URL = "https://ragoria.vercel.app/android/ragoria-android.apk";

    private static void verifier(boolean ok, String quoi) {
        if (ok) System.out.println("ok    " + quoi);
        else {
            echecs++;
            System.err.println("ÉCHEC " + quoi);
        }
    }

    private static boolean refusee(String version, int code, String url, long taille, String sha) {
        try {
            Annonce.valider(version, code, url, taille, sha, Collections.emptyList());
            return false;
        } catch (Annonce.Refus r) {
            return true;
        }
    }

    public static void main(String[] args) throws Exception {
        Annonce a = Annonce.valider("0.3.0", 190, URL, 72_936_509, SHA,
                Arrays.asList("  Mise à jour   dans l'application ", "", null, "x".repeat(300)));
        verifier(a.notes.size() == 2 && a.notes.get(0).equals("Mise à jour dans l'application"), "notes nettoyées");
        verifier(a.notes.get(1).length() == Annonce.NOTE_LONGUEUR_MAX && a.notes.get(1).endsWith("…"), "note trop longue raccourcie");
        verifier(a.plusRecenteQue(185) && !a.plusRecenteQue(190) && !a.plusRecenteQue(191), "comparaison des codes de version");
        List<String> dix = Collections.nCopies(12, "n");
        verifier(Annonce.valider("1.0", 1, URL, 1, SHA, dix).notes.size() == Annonce.NOTES_MAX, "8 nouveautés au plus");

        verifier(Annonce.adresseAutorisee("https://abc123.public.blob.vercel-storage.com/android/r-0.3.0.apk"), "espace public Vercel accepté");
        verifier(!Annonce.adresseAutorisee("http://ragoria.vercel.app/android/r.apk"), "http refusé");
        verifier(!Annonce.adresseAutorisee("https://ragoria.vercel.app.evil.com/r.apk"), "hôte imité refusé");
        verifier(!Annonce.adresseAutorisee("https://evil.com/x/ragoria.vercel.app/r.apk"), "hôte étranger refusé");
        verifier(!Annonce.adresseAutorisee("https://a.b.public.blob.vercel-storage.com/r.apk"), "sous-domaine imbriqué refusé");
        verifier(!Annonce.adresseAutorisee("https://user@ragoria.vercel.app/r.apk"), "identifiant dans l'adresse refusé");
        verifier(!Annonce.adresseAutorisee("https://ragoria.vercel.app:8443/r.apk"), "port particulier refusé");
        verifier(!Annonce.adresseAutorisee("https://ragoria.vercel.app/android/version.json"), "fichier autre qu'un APK refusé");
        verifier(!Annonce.adresseAutorisee(null), "adresse absente refusée");

        verifier(refusee("v3", 1, URL, 1, SHA), "version mal formée refusée");
        verifier(refusee("0.3.0", 0, URL, 1, SHA), "code nul refusé");
        verifier(refusee("0.3.0", 1, URL, 0, SHA), "taille nulle refusée");
        verifier(refusee("0.3.0", 1, URL, Annonce.TAILLE_MAX + 1, SHA), "taille excessive refusée");
        verifier(refusee("0.3.0", 1, URL, 1, SHA.toUpperCase()), "empreinte mal formée refusée");

        verifier(Annonce.taille(850_000).equals("850 Ko"), "taille en Ko");
        verifier(Annonce.taille(4_210_000).equals("4,2 Mo"), "taille en Mo avec décimale");
        verifier(Annonce.taille(72_936_509).equals("73 Mo"), "taille arrondie");
        verifier(Annonce.progression(12_400_000, 72_936_509).equals("12 Mo sur 73 Mo · 17 %"), "progression");

        File f = File.createTempFile("annonce", ".bin");
        try (FileOutputStream o = new FileOutputStream(f)) {
            o.write("abc".getBytes(StandardCharsets.US_ASCII));
        }
        verifier(Annonce.sha256(f).equals("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"), "empreinte SHA-256");
        //noinspection ResultOfMethodCallIgnored
        f.delete();

        if (echecs > 0) {
            System.err.println(echecs + " contrôle(s) en échec");
            System.exit(1);
        }
        System.out.println("Annonce : tous les contrôles passent");
    }
}
