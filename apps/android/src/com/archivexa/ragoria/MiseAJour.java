// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
package com.archivexa.ragoria;

import android.Manifest;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.job.JobInfo;
import android.app.job.JobScheduler;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageInfo;
import android.content.pm.PackageInstaller;
import android.content.pm.PackageManager;
import android.content.pm.Signature;
import android.content.pm.SigningInfo;
import android.os.Build;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.concurrent.atomic.AtomicBoolean;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * Mise à jour de l'application depuis le site Ragoria (ADR-0052) : annonce, téléchargement avec
 * reprise, contrôles (empreinte, paquet, version, signature), installation par l'installateur
 * d'Android, notification et vérification quotidienne. Aucune bibliothèque tierce.
 */
final class MiseAJour {
    static final String MANIFESTE = "https://ragoria.vercel.app/android/version.json";
    static final String ACTION_INSTALLATION = "com.archivexa.ragoria.INSTALLATION";
    static final String ACTION_OUVRIR = "com.archivexa.ragoria.MISE_A_JOUR";
    private static final String CANAL = "mises-a-jour";
    private static final int TRAVAIL = 52;
    private static final int NOTIFICATION = 52;
    private static final int OR = 0xFF0F0F11;

    // Préférences (fichier séparé : rien à voir avec le serveur choisi)
    static final String PREFS = "ragoria-maj";
    static final String P_NOTIFS = "notifications";
    static final String P_NOTIFS_DEMANDE = "notifications-demandees";
    static final String P_NOTIFIE = "code-notifie";
    static final String P_PLUS_TARD = "plus-tard-code";
    static final String P_PLUS_TARD_JUSQUA = "plus-tard-jusqua";
    static final String P_VERIF = "derniere-verification";
    static final String P_LANCEMENTS = "lancements";
    static final String P_CODE_VU = "code-vu";
    static final String P_NOTES = "notes-en-attente";
    static final String P_NOTES_CODE = "notes-code";

    private MiseAJour() {
    }

    interface Progres {
        void avance(long recu, long total);
    }

    static final class Echec extends Exception {
        private static final long serialVersionUID = 1L;

        Echec(String message) {
            super(message);
        }
    }

    static SharedPreferences prefs(Context c) {
        return c.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    static long codeActuel(Context c) {
        try {
            PackageInfo p = c.getPackageManager().getPackageInfo(c.getPackageName(), 0);
            return Build.VERSION.SDK_INT >= 28 ? p.getLongVersionCode() : p.versionCode;
        } catch (PackageManager.NameNotFoundException e) {
            return Long.MAX_VALUE; // ne propose rien plutôt que n'importe quoi
        }
    }

    static String versionActuelle(Context c) {
        try {
            return c.getPackageManager().getPackageInfo(c.getPackageName(), 0).versionName;
        } catch (PackageManager.NameNotFoundException e) {
            return "?";
        }
    }

    // ------------------------------------------------------------------ annonce

    /** Lit version.json : l'annonce si une version plus récente existe, sinon null. */
    static Annonce chercher(Context c) throws Echec {
        String json;
        HttpURLConnection h = null;
        try {
            h = (HttpURLConnection) new URL(MANIFESTE).openConnection();
            h.setConnectTimeout(10_000);
            h.setReadTimeout(15_000);
            h.setUseCaches(false);
            h.setRequestProperty("Accept", "application/json");
            h.setRequestProperty("User-Agent", "RagoriaAndroid/" + versionActuelle(c));
            if (h.getResponseCode() != 200) throw new Echec("Le site Ragoria ne répond pas (" + h.getResponseCode() + ").");
            try (InputStream in = h.getInputStream()) {
                json = lire(in, 64 * 1024);
            }
        } catch (IOException e) {
            throw new Echec("Pas de connexion au site Ragoria.");
        } finally {
            if (h != null) h.disconnect();
        }
        prefs(c).edit().putLong(P_VERIF, System.currentTimeMillis()).apply();
        Annonce a = analyser(json);
        return a.plusRecenteQue(codeActuel(c)) ? a : null;
    }

    static Annonce analyser(String json) throws Echec {
        try {
            JSONObject o = new JSONObject(json);
            List<String> notes = new ArrayList<>();
            JSONArray n = o.optJSONArray("notes");
            if (n != null) for (int i = 0; i < n.length(); i++) notes.add(n.optString(i, ""));
            return Annonce.valider(o.getString("version"), o.getInt("code"), o.getString("url"), o.getLong("size"),
                    o.getString("sha256"), notes);
        } catch (JSONException | Annonce.Refus e) {
            throw new Echec("Annonce de version illisible.");
        }
    }

    private static String lire(InputStream in, int max) throws IOException {
        ByteArrayOutputStream b = new ByteArrayOutputStream();
        byte[] t = new byte[8192];
        int n;
        while ((n = in.read(t)) > 0) {
            b.write(t, 0, n);
            if (b.size() > max) throw new IOException("réponse trop longue");
        }
        return new String(b.toByteArray(), StandardCharsets.UTF_8);
    }

    // ------------------------------------------------------------------ téléchargement

    static File dossier(Context c) {
        File d = new File(c.getCacheDir(), "mises-a-jour");
        //noinspection ResultOfMethodCallIgnored
        d.mkdirs();
        return d;
    }

    static File fichier(Context c, Annonce a) {
        return new File(dossier(c), "ragoria-" + a.code + ".apk");
    }

    /** Efface les téléchargements d'autres versions, et ceux devenus inutiles. */
    static void nettoyer(Context c, int garder) {
        File[] l = dossier(c).listFiles();
        if (l == null) return;
        for (File f : l) if (!f.getName().equals("ragoria-" + garder + ".apk") && !f.getName().equals("ragoria-" + garder + ".apk.part"))
            //noinspection ResultOfMethodCallIgnored
            f.delete();
    }

    /**
     * Télécharge l'APK annoncé. Un téléchargement interrompu reprend où il s'était arrêté (en-tête
     * Range) : utile sur une connexion mobile instable. Le fichier n'est rendu qu'une fois son
     * empreinte vérifiée.
     */
    static File telecharger(Context c, Annonce a, Progres p, AtomicBoolean annule) throws Echec {
        nettoyer(c, a.code);
        File fin = fichier(c, a);
        if (fin.length() == a.taille && empreinte(fin).equals(a.sha256)) return fin;
        File part = new File(dossier(c), fin.getName() + ".part");
        if (part.length() >= a.taille) {
            // Tout était reçu quand l'application s'est arrêtée : redemander la suite, qui n'existe pas, serait refusé.
            if (empreinte(part).equals(a.sha256) && part.renameTo(fin)) return fin;
            //noinspection ResultOfMethodCallIgnored
            part.delete();
        }
        String adresse = a.url;
        for (int essai = 0; essai < 3; essai++) {
            long deja = part.length();
            HttpURLConnection h = null;
            try {
                h = (HttpURLConnection) new URL(adresse).openConnection();
                h.setConnectTimeout(15_000);
                h.setReadTimeout(30_000);
                h.setInstanceFollowRedirects(false);
                h.setRequestProperty("User-Agent", "RagoriaAndroid/" + versionActuelle(c));
                if (deja > 0) h.setRequestProperty("Range", "bytes=" + deja + "-");
                int r = h.getResponseCode();
                if (r == 301 || r == 302 || r == 303 || r == 307 || r == 308) {
                    String suite = h.getHeaderField("Location");
                    String absolue = suite == null ? null : new URL(new URL(adresse), suite).toString();
                    if (absolue == null || !Annonce.adresseAutorisee(absolue)) throw new Echec("Redirection refusée.");
                    adresse = absolue;
                    continue;
                }
                boolean reprise = r == 206 && deja > 0;
                if (!reprise && r != 200) throw new Echec("Le téléchargement a été refusé (" + r + ").");
                long recu = reprise ? deja : 0;
                try (InputStream in = h.getInputStream(); OutputStream out = new FileOutputStream(part, reprise)) {
                    byte[] t = new byte[64 * 1024];
                    int n;
                    long dernier = 0;
                    while ((n = in.read(t)) > 0) {
                        if (annule.get()) throw new Echec("annulé");
                        recu += n;
                        if (recu > a.taille) throw new Echec("Le fichier reçu est plus gros qu'annoncé.");
                        out.write(t, 0, n);
                        long maintenant = System.nanoTime();
                        if (maintenant - dernier > 120_000_000L) {
                            dernier = maintenant;
                            p.avance(recu, a.taille);
                        }
                    }
                }
                p.avance(recu, a.taille);
                if (recu != a.taille) throw new IOException("téléchargement incomplet");
                if (!empreinte(part).equals(a.sha256)) {
                    //noinspection ResultOfMethodCallIgnored
                    part.delete();
                    throw new Echec("Le fichier reçu ne correspond pas à la version annoncée. Réessayez.");
                }
                if (!part.renameTo(fin)) throw new Echec("Espace de stockage indisponible.");
                return fin;
            } catch (IOException e) {
                if (annule.get()) throw new Echec("annulé");
                if (essai == 2) throw new Echec("La connexion a été interrompue. Le téléchargement reprendra où il s'est arrêté.");
                try {
                    Thread.sleep(1500L * (essai + 1));
                } catch (InterruptedException ie) {
                    Thread.currentThread().interrupt();
                    throw new Echec("annulé");
                }
            } finally {
                if (h != null) h.disconnect();
            }
        }
        throw new Echec("Trop de redirections.");
    }

    private static String empreinte(File f) throws Echec {
        try {
            return Annonce.sha256(f);
        } catch (IOException e) {
            throw new Echec("Fichier illisible.");
        }
    }

    // ------------------------------------------------------------------ contrôles avant installation

    /** Même application, version annoncée, signée par la même clé que l'application installée. */
    static void controler(Context c, File apk, Annonce a) throws Echec {
        PackageManager pm = c.getPackageManager();
        int drapeau = Build.VERSION.SDK_INT >= 28 ? PackageManager.GET_SIGNING_CERTIFICATES : PackageManager.GET_SIGNATURES;
        PackageInfo nouveau = pm.getPackageArchiveInfo(apk.getPath(), drapeau);
        if (nouveau == null) throw new Echec("Le fichier téléchargé n'est pas une application Android.");
        if (!c.getPackageName().equals(nouveau.packageName)) throw new Echec("Le fichier téléchargé n'est pas Ragoria.");
        long code = Build.VERSION.SDK_INT >= 28 ? nouveau.getLongVersionCode() : nouveau.versionCode;
        if (code != a.code || code <= codeActuel(c)) throw new Echec("La version téléchargée n'est pas celle annoncée.");
        Set<String> siennes = empreintes(nouveau);
        if (siennes.isEmpty()) return; // certaines versions d'Android ne lisent pas la signature d'une archive : Android la vérifie à l'installation
        try {
            Set<String> miennes = empreintes(pm.getPackageInfo(c.getPackageName(), drapeau));
            siennes.retainAll(miennes);
            if (siennes.isEmpty()) throw new Echec("La mise à jour n'est pas signée par Archivexa : installation refusée.");
        } catch (PackageManager.NameNotFoundException e) {
            throw new Echec("Application introuvable.");
        }
    }

    private static Set<String> empreintes(PackageInfo p) {
        Signature[] s = null;
        if (Build.VERSION.SDK_INT >= 28) {
            SigningInfo si = p.signingInfo;
            if (si != null) s = si.hasMultipleSigners() ? si.getApkContentsSigners() : si.getSigningCertificateHistory();
        } else {
            s = p.signatures;
        }
        Set<String> r = new HashSet<>();
        if (s == null) return r;
        try {
            MessageDigest md = MessageDigest.getInstance("SHA-256");
            for (Signature x : s) r.add(Annonce.hex(md.digest(x.toByteArray())));
        } catch (NoSuchAlgorithmException ignore) {
            // SHA-256 existe toujours sur Android
        }
        return r;
    }

    // ------------------------------------------------------------------ installation

    /** Android autorise-t-il Ragoria à installer ses mises à jour ? */
    static boolean peutInstaller(Context c) {
        return c.getPackageManager().canRequestPackageInstalls();
    }

    /**
     * Remet l'APK à l'installateur d'Android. Le résultat revient à MainActivity (ACTION_INSTALLATION) :
     * confirmation à demander à l'utilisateur, succès ou échec.
     */
    static void installer(Context c, File apk) throws Echec {
        PackageInstaller pi = c.getPackageManager().getPackageInstaller();
        PackageInstaller.SessionParams sp = new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        sp.setAppPackageName(c.getPackageName());
        sp.setSize(apk.length());
        sp.setInstallReason(PackageManager.INSTALL_REASON_USER);
        if (Build.VERSION.SDK_INT >= 31) sp.setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_NOT_REQUIRED);
        int id;
        try {
            id = pi.createSession(sp);
        } catch (IOException e) {
            throw new Echec("L'installateur d'Android est indisponible.");
        }
        try (PackageInstaller.Session s = pi.openSession(id)) {
            try (InputStream in = new FileInputStream(apk); OutputStream out = s.openWrite("ragoria.apk", 0, apk.length())) {
                byte[] t = new byte[64 * 1024];
                int n;
                while ((n = in.read(t)) > 0) out.write(t, 0, n);
                s.fsync(out);
            }
            Intent retour = new Intent(c, MainActivity.class).setAction(ACTION_INSTALLATION);
            int drapeaux = PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 31 ? PendingIntent.FLAG_MUTABLE : 0);
            s.commit(PendingIntent.getActivity(c, id, retour, drapeaux).getIntentSender());
        } catch (IOException | SecurityException e) {
            pi.abandonSession(id);
            throw new Echec("L'installation n'a pas pu commencer.");
        }
    }

    /** Nouveautés gardées pour l'écran « Ragoria est à jour » après l'installation. */
    static void garderNotes(Context c, Annonce a) {
        prefs(c).edit().putString(P_NOTES, String.join("\n", a.notes)).putInt(P_NOTES_CODE, a.code).apply();
    }

    // ------------------------------------------------------------------ notifications

    static boolean notificationsAutorisees(Context c) {
        if (!prefs(c).getBoolean(P_NOTIFS, true)) return false;
        if (Build.VERSION.SDK_INT >= 33 && c.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) return false;
        NotificationManager nm = c.getSystemService(NotificationManager.class);
        return nm != null && nm.areNotificationsEnabled();
    }

    static void creerCanal(Context c) {
        NotificationManager nm = c.getSystemService(NotificationManager.class);
        if (nm == null) return;
        NotificationChannel ch = new NotificationChannel(CANAL, "Nouvelles versions", NotificationManager.IMPORTANCE_DEFAULT);
        ch.setDescription("Une notification quand une nouvelle version de Ragoria est prête, avec ses nouveautés.");
        ch.setShowBadge(true);
        nm.createNotificationChannel(ch);
    }

    /** Une seule notification par version ; jamais si l'utilisateur l'a refusée. */
    static void notifier(Context c, Annonce a) {
        SharedPreferences p = prefs(c);
        if (!notificationsAutorisees(c) || p.getInt(P_NOTIFIE, 0) == a.code) return;
        creerCanal(c);
        Intent ouvrir = new Intent(c, MainActivity.class).setAction(ACTION_OUVRIR).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        PendingIntent pi = PendingIntent.getActivity(c, 0, ouvrir, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        StringBuilder detail = new StringBuilder();
        for (String n : a.notes) detail.append(detail.length() == 0 ? "" : "\n").append("• ").append(n);
        String resume = a.notes.isEmpty() ? "Touchez pour mettre à jour (" + Annonce.taille(a.taille) + ")." : a.notes.get(0);
        Notification n = new Notification.Builder(c, CANAL)
                .setSmallIcon(R.drawable.ic_notification)
                .setColor(OR)
                .setContentTitle("Ragoria " + a.version + " est disponible")
                .setContentText(resume)
                .setStyle(new Notification.BigTextStyle().bigText(detail.length() == 0 ? resume : detail.toString()))
                .setSubText(Annonce.taille(a.taille))
                .setContentIntent(pi)
                .addAction(new Notification.Action.Builder(null, "Mettre à jour", pi).build())
                .setAutoCancel(true)
                .setOnlyAlertOnce(true)
                .setCategory(Notification.CATEGORY_RECOMMENDATION)
                .build();
        NotificationManager nm = c.getSystemService(NotificationManager.class);
        if (nm == null) return;
        try {
            nm.notify(NOTIFICATION, n);
            p.edit().putInt(P_NOTIFIE, a.code).apply();
        } catch (SecurityException ignore) {
            // permission retirée entre-temps
        }
    }

    static void effacerNotification(Context c) {
        NotificationManager nm = c.getSystemService(NotificationManager.class);
        if (nm != null) nm.cancel(NOTIFICATION);
    }

    /** Vérification quotidienne, réseau requis, conservée au redémarrage du téléphone. */
    static void planifier(Context c) {
        JobScheduler js = c.getSystemService(JobScheduler.class);
        if (js == null || js.getPendingJob(TRAVAIL) != null) return;
        JobInfo j = new JobInfo.Builder(TRAVAIL, new ComponentName(c, VerifJob.class))
                .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
                .setPeriodic(24L * 3600 * 1000, 6L * 3600 * 1000)
                .setPersisted(true)
                .build();
        js.schedule(j);
    }
}
