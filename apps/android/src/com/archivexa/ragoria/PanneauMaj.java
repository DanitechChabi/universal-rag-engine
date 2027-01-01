// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
package com.archivexa.ragoria;

import android.Manifest;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageInstaller;
import android.content.pm.PackageManager;
import android.content.res.ColorStateList;
import android.content.res.Configuration;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.ConnectivityManager;
import android.net.Uri;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.text.format.DateUtils;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.HapticFeedbackConstants;
import android.view.View;
import android.view.ViewGroup;
import android.view.animation.DecelerateInterpolator;
import android.view.animation.PathInterpolator;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.Switch;
import android.widget.TextView;

import java.io.File;
import java.util.Arrays;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicBoolean;

import org.json.JSONException;
import org.json.JSONObject;

/**
 * Mise à jour dans l'application (ADR-0052) : panneau qui monte du bas de l'écran à chaque étape
 * (proposition, téléchargement, autorisation, installation, nouveautés) et écran « À propos ».
 * Le téléchargement continue si l'on masque le panneau ; il revient quand tout est prêt.
 */
final class PanneauMaj {
    /** Ce que l'activité principale prête au panneau. */
    interface Hote {
        /** L'interface de Ragoria est affichée (ni écran de serveur, ni erreur, ni démarrage). */
        boolean libre();

        void barresArdoise(boolean ardoise);

        void changerServeur();

        String serveur();
    }

    static final int REQ_NOTIFS = 5;
    private static final long PLUS_TARD = 3L * 24 * 3600 * 1000;
    /** Vrai une fois la première page chargée : avant, le retour dans l'application ne vérifie rien. */
    private boolean premiereFaite;
    /** Vérification à l'ouverture ou au retour dans l'application, au plus une fois par heure. */
    private static final long INTERVALLE = 3600L * 1000;

    private static final int OR = 0xFFF4F4F5;
    private static final int OR_FONCE = 0xFF0F0F11;
    private static final int ARDOISE = 0xFF0F0F11;
    private static final int CRAIE = 0xFFF4F4F5;
    private static final int GRIS = 0xFF9C9DA5;
    private static final int TRAIT = 0xFF3A3A40;
    private static final int ROUGE = 0xFFF2716B;

    private enum Etat { AUCUN, PROPOSE, TELECHARGE, VERIFIE, AUTORISER, PRET, INSTALLE, ERREUR, A_JOUR, NOTIFS }

    private final Activity a;
    private final FrameLayout racine;
    private final Hote hote;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private final ExecutorService fond = Executors.newSingleThreadExecutor();

    private Etat etat = Etat.AUCUN;
    private Annonce annonce;
    private File pret;
    private AtomicBoolean annule;
    private boolean enTelechargement;
    private boolean recherche;
    private String erreur;
    private long recu;

    // panneau
    private FrameLayout voile;
    private LinearLayout carte;
    private ProgressBar barre;
    private TextView avancement;
    // écran « À propos »
    private View apropos;
    private TextView statutAPropos;
    private Button actionAPropos;
    private Switch interrupteur;

    PanneauMaj(Activity a, FrameLayout racine, Hote hote) {
        this.a = a;
        this.racine = racine;
        this.hote = hote;
    }

    // ================================================================== cycle de vie

    void demarrer() {
        SharedPreferences p = MiseAJour.prefs(a);
        p.edit().putInt(MiseAJour.P_LANCEMENTS, p.getInt(MiseAJour.P_LANCEMENTS, 0) + 1).apply();
        MiseAJour.creerCanal(a);
        try {
            MiseAJour.planifier(a);
        } catch (RuntimeException ignore) {
            // planificateur indisponible : la vérification à l'ouverture suffit
        }
    }

    void liberer() {
        if (annule != null) annule.set(true);
        fond.shutdownNow();
    }

    /** Première page de Ragoria affichée : nouveautés d'une version tout juste installée, sinon vérification. */
    void apresChargement() {
        premiereFaite = true;
        SharedPreferences p = MiseAJour.prefs(a);
        long code = MiseAJour.codeActuel(a);
        long vu = p.getLong(MiseAJour.P_CODE_VU, 0);
        p.edit().putLong(MiseAJour.P_CODE_VU, code).apply();
        if (vu != 0 && code > vu) {
            MiseAJour.nettoyer(a, -1);
            MiseAJour.effacerNotification(a);
            if (p.getInt(MiseAJour.P_NOTES_CODE, 0) == code) {
                ui.postDelayed(() -> afficher(Etat.A_JOUR), 600);
                return;
            }
        }
        if (System.currentTimeMillis() - p.getLong(MiseAJour.P_VERIF, 0) < INTERVALLE && annonce == null) {
            ui.postDelayed(this::peutEtreProposerNotifications, 1500);
            return;
        }
        rechercher(false);
    }

    /** Intentions reçues par l'activité : notification touchée, résultat de l'installateur. */
    boolean surIntent(Intent i) {
        if (i == null) return false;
        if (MiseAJour.ACTION_OUVRIR.equals(i.getAction())) {
            MiseAJour.effacerNotification(a);
            if (annonce != null) afficher(enTelechargement ? Etat.TELECHARGE : pret != null ? Etat.PRET : Etat.PROPOSE);
            else rechercher(true);
            return true;
        }
        if (MiseAJour.ACTION_INSTALLATION.equals(i.getAction())) {
            int statut = i.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE);
            if (statut == PackageInstaller.STATUS_PENDING_USER_ACTION) {
                Intent confirmer = Build.VERSION.SDK_INT >= 33
                        ? i.getParcelableExtra(Intent.EXTRA_INTENT, Intent.class)
                        : i.getParcelableExtra(Intent.EXTRA_INTENT);
                if (confirmer != null) {
                    try {
                        a.startActivity(confirmer);
                    } catch (ActivityNotFoundException e) {
                        echec("L'installateur d'Android est indisponible.");
                    }
                }
            } else if (statut == PackageInstaller.STATUS_SUCCESS) {
                afficher(Etat.INSTALLE); // en pratique, Android relance l'application sur la nouvelle version
            } else if (statut == PackageInstaller.STATUS_FAILURE_ABORTED) {
                afficher(Etat.PRET); // l'utilisateur a renoncé : on garde le fichier prêt
            } else {
                String m = i.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE);
                echec(statut == PackageInstaller.STATUS_FAILURE_STORAGE
                        ? "Pas assez d'espace sur le téléphone pour installer la mise à jour."
                        : statut == PackageInstaller.STATUS_FAILURE_CONFLICT || statut == PackageInstaller.STATUS_FAILURE_INCOMPATIBLE
                        ? "Android a refusé cette mise à jour (" + (m == null ? "conflit" : m) + ")."
                        : "L'installation n'a pas abouti.");
            }
            return true;
        }
        return false;
    }

    /** Retour des réglages d'Android (« Autoriser depuis cette source »). */
    void surReprise() {
        if (etat == Etat.AUTORISER && MiseAJour.peutInstaller(a)) installer();
        if (apropos != null) majAPropos();
        else if (voile == null && annonce == null && premiereFaite
                && System.currentTimeMillis() - MiseAJour.prefs(a).getLong(MiseAJour.P_VERIF, 0) >= INTERVALLE) {
            rechercher(false);
        }
    }

    /** Bouton Retour : ferme l'écran « À propos », puis le panneau (le téléchargement continue). */
    boolean retour() {
        if (voile != null) {
            cacher();
            return true;
        }
        if (apropos != null) {
            fermerAPropos();
            return true;
        }
        return false;
    }

    void resultatNotifications(boolean accorde) {
        MiseAJour.prefs(a).edit().putBoolean(MiseAJour.P_NOTIFS, accorde).apply();
        if (interrupteur != null) interrupteur.setChecked(MiseAJour.notificationsAutorisees(a));
    }

    /** Pour la page (Mon compte) : version, et mise à jour disponible. */
    String info() {
        try {
            JSONObject o = new JSONObject().put("version", MiseAJour.versionActuelle(a)).put("code", MiseAJour.codeActuel(a));
            if (annonce != null) o.put("update", new JSONObject().put("version", annonce.version).put("size", annonce.taille));
            return o.toString();
        } catch (JSONException e) {
            return "{}";
        }
    }

    // ================================================================== logique

    private void rechercher(boolean manuel) {
        if (recherche) return;
        recherche = true;
        majAPropos();
        fond.execute(() -> {
            Annonce trouvee = null;
            String probleme = null;
            try {
                trouvee = MiseAJour.chercher(a);
            } catch (MiseAJour.Echec e) {
                probleme = e.getMessage();
            }
            Annonce t = trouvee;
            String pb = probleme;
            ui.post(() -> {
                recherche = false;
                if (a.isFinishing() || a.isDestroyed()) return;
                if (t != null && (annonce == null || annonce.code != t.code)) {
                    annonce = t;
                    pret = null;
                }
                if (t == null && pb == null) annonce = null;
                majAPropos();
                if (pb != null) {
                    if (manuel && apropos == null) echec(pb);
                    return;
                }
                if (t == null) {
                    if (!manuel) ui.postDelayed(this::peutEtreProposerNotifications, 1500);
                    return;
                }
                if (manuel || !reporte(t)) afficher(Etat.PROPOSE);
            });
        });
    }

    private boolean reporte(Annonce t) {
        SharedPreferences p = MiseAJour.prefs(a);
        return p.getInt(MiseAJour.P_PLUS_TARD, 0) == t.code && System.currentTimeMillis() < p.getLong(MiseAJour.P_PLUS_TARD_JUSQUA, 0);
    }

    private void plusTard() {
        if (annonce != null) {
            MiseAJour.prefs(a).edit().putInt(MiseAJour.P_PLUS_TARD, annonce.code)
                    .putLong(MiseAJour.P_PLUS_TARD_JUSQUA, System.currentTimeMillis() + PLUS_TARD).apply();
        }
        cacher();
    }

    private void telecharger() {
        if (annonce == null || enTelechargement) return;
        Annonce t = annonce;
        enTelechargement = true;
        recu = 0;
        annule = new AtomicBoolean(false);
        AtomicBoolean ceStop = annule;
        afficher(Etat.TELECHARGE);
        fond.execute(() -> {
            File f = null;
            String pb = null;
            try {
                f = MiseAJour.telecharger(a, t, (r, total) -> ui.post(() -> progres(r, total)), ceStop);
                ui.post(() -> afficher(Etat.VERIFIE));
                MiseAJour.controler(a, f, t);
            } catch (MiseAJour.Echec e) {
                pb = e.getMessage();
            }
            File fichier = f;
            String probleme = pb;
            ui.post(() -> {
                enTelechargement = false;
                if (a.isFinishing() || a.isDestroyed()) return;
                if (ceStop.get()) return; // annulé : le panneau est déjà fermé
                if (probleme != null) {
                    echec(probleme);
                    return;
                }
                pret = fichier;
                MiseAJour.garderNotes(a, t);
                if (voile != null) voile.performHapticFeedback(Build.VERSION.SDK_INT >= 30 ? HapticFeedbackConstants.CONFIRM : HapticFeedbackConstants.LONG_PRESS);
                if (MiseAJour.peutInstaller(a)) afficher(Etat.PRET);
                else afficher(Etat.AUTORISER);
            });
        });
    }

    private void annuler() {
        if (annule != null) annule.set(true);
        enTelechargement = false;
        cacher();
    }

    private void autoriser() {
        try {
            a.startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:" + a.getPackageName())));
        } catch (ActivityNotFoundException e) {
            echec("Ouvrez les réglages d'Android, puis autorisez Ragoria à installer des applications.");
        }
    }

    private void installer() {
        if (pret == null || !pret.isFile()) {
            pret = null;
            telecharger();
            return;
        }
        if (!MiseAJour.peutInstaller(a)) {
            afficher(Etat.AUTORISER);
            return;
        }
        afficher(Etat.INSTALLE);
        File f = pret;
        fond.execute(() -> {
            String pb = null;
            try {
                MiseAJour.installer(a, f);
            } catch (MiseAJour.Echec e) {
                pb = e.getMessage();
            }
            String probleme = pb;
            if (probleme != null) ui.post(() -> echec(probleme));
        });
    }

    private void echec(String message) {
        erreur = message;
        afficher(Etat.ERREUR);
    }

    // ================================================================== notifications

    /** Une seule fois, à la deuxième ouverture au plus tôt, et jamais en même temps qu'autre chose. */
    private void peutEtreProposerNotifications() {
        if (Build.VERSION.SDK_INT < 33 || voile != null || apropos != null || !hote.libre()) return;
        SharedPreferences p = MiseAJour.prefs(a);
        if (p.getBoolean(MiseAJour.P_NOTIFS_DEMANDE, false) || p.getInt(MiseAJour.P_LANCEMENTS, 0) < 2) return;
        if (a.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED) return;
        p.edit().putBoolean(MiseAJour.P_NOTIFS_DEMANDE, true).apply();
        afficher(Etat.NOTIFS);
    }

    private void demanderNotifications() {
        MiseAJour.prefs(a).edit().putBoolean(MiseAJour.P_NOTIFS, true).putBoolean(MiseAJour.P_NOTIFS_DEMANDE, true).apply();
        if (Build.VERSION.SDK_INT < 33) {
            if (!MiseAJour.notificationsAutorisees(a)) ouvrirReglagesNotifications();
            return;
        }
        if (a.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED) {
            if (!MiseAJour.notificationsAutorisees(a)) ouvrirReglagesNotifications();
            return;
        }
        // Après un refus définitif, Android ne montre plus sa question : on ouvre ses réglages.
        if (MiseAJour.prefs(a).getBoolean("notifications-refusees", false) && !a.shouldShowRequestPermissionRationale(Manifest.permission.POST_NOTIFICATIONS)) {
            ouvrirReglagesNotifications();
            return;
        }
        a.requestPermissions(new String[] {Manifest.permission.POST_NOTIFICATIONS}, REQ_NOTIFS);
    }

    void permissionNotifications(boolean accorde) {
        if (!accorde) MiseAJour.prefs(a).edit().putBoolean("notifications-refusees", true).apply();
        resultatNotifications(accorde);
    }

    private void ouvrirReglagesNotifications() {
        try {
            a.startActivity(new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, a.getPackageName()));
        } catch (ActivityNotFoundException ignore) {
            // réglages introuvables
        }
    }

    // ================================================================== panneau

    private boolean sombre() {
        return (a.getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK) == Configuration.UI_MODE_NIGHT_YES;
    }

    private int dp(float v) {
        return Math.round(TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v, a.getResources().getDisplayMetrics()));
    }

    private int encre() {
        return sombre() ? CRAIE : 0xFF0F0F11;
    }

    private int doux() {
        return sombre() ? GRIS : 0xFF6B6C74;
    }

    private int accent() {
        return sombre() ? OR : OR_FONCE;
    }

    private GradientDrawable fond(int couleur, int trait, float rayon) {
        GradientDrawable g = new GradientDrawable();
        g.setColor(couleur);
        g.setCornerRadius(dp(rayon));
        if (trait != 0) g.setStroke(dp(1), trait);
        return g;
    }

    private TextView texte(String s, float taille, int couleur, boolean gras) {
        TextView t = new TextView(a);
        t.setText(s);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, taille);
        t.setTextColor(couleur);
        t.setLineSpacing(0, 1.25f);
        if (gras) t.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        return t;
    }

    private TextView etiquette(String s, int couleur) {
        TextView t = texte(s.toUpperCase(java.util.Locale.FRANCE), 12, couleur, true);
        t.setLetterSpacing(0.08f);
        return t;
    }

    private Button bouton(String s, boolean principal, boolean surArdoise) {
        Button b = new Button(a);
        b.setText(s);
        b.setAllCaps(false);
        b.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16);
        b.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        boolean nuit = surArdoise || sombre();
        b.setTextColor(principal ? ARDOISE : nuit ? CRAIE : 0xFF0F0F11);
        b.setBackground(principal ? fond(OR, 0, 14) : fond(Color.TRANSPARENT, nuit ? TRAIT : 0xFFD6D7DB, 14));
        b.setStateListAnimator(null);
        b.setMinHeight(dp(52));
        return b;
    }

    private LinearLayout.LayoutParams ligne(int haut) {
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        p.topMargin = dp(haut);
        return p;
    }

    private View nouveautes(List<String> notes, int couleurTexte) {
        LinearLayout l = new LinearLayout(a);
        l.setOrientation(LinearLayout.VERTICAL);
        for (String n : notes) {
            LinearLayout r = new LinearLayout(a);
            r.setOrientation(LinearLayout.HORIZONTAL);
            View point = new View(a);
            point.setBackground(fond(accent(), 0, 3));
            LinearLayout.LayoutParams pp = new LinearLayout.LayoutParams(dp(6), dp(6));
            pp.topMargin = dp(9);
            pp.rightMargin = dp(12);
            r.addView(point, pp);
            r.addView(texte(n, 15, couleurTexte, false), new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
            l.addView(r, ligne(l.getChildCount() == 0 ? 0 : 8));
        }
        return l;
    }

    private ProgressBar barreProgres(boolean indeterminee) {
        ProgressBar p = new ProgressBar(a, null, android.R.attr.progressBarStyleHorizontal);
        p.setIndeterminate(indeterminee);
        p.setMax(1000);
        p.setProgressTintList(ColorStateList.valueOf(OR));
        p.setIndeterminateTintList(ColorStateList.valueOf(OR));
        p.setProgressBackgroundTintList(ColorStateList.valueOf(sombre() ? 0xFF26262A : 0xFFE4E4E8));
        return p;
    }

    private void progres(long r, long total) {
        recu = r;
        if (barre != null && etat == Etat.TELECHARGE) {
            barre.setIndeterminate(false);
            barre.setProgress((int) (r * 1000 / Math.max(1, total)), true);
        }
        if (avancement != null && etat == Etat.TELECHARGE) avancement.setText(Annonce.progression(r, total));
        if (apropos != null) majAPropos();
    }

    /** Contenu du panneau pour l'état demandé, avec un fondu entre deux états. */
    private void afficher(Etat e) {
        if (!hote.libre() && e != Etat.INSTALLE && e != Etat.ERREUR && apropos == null) {
            // Écran de serveur ou d'erreur affiché : on reviendra plus tard.
            if (e == Etat.PRET || e == Etat.AUTORISER) etat = e;
            return;
        }
        etat = e;
        barre = null;
        avancement = null;
        LinearLayout c = new LinearLayout(a);
        c.setOrientation(LinearLayout.VERTICAL);
        int fort = encre();
        int faible = doux();
        String versionActuelle = MiseAJour.versionActuelle(a);
        Button principal = null;
        Button second = null;
        switch (e) {
            case PROPOSE: {
                c.addView(etiquette("Nouvelle version", accent()));
                c.addView(texte("Ragoria " + annonce.version, 26, fort, true), ligne(6));
                c.addView(texte("Vous avez la " + versionActuelle + " · " + Annonce.taille(annonce.taille) + " à télécharger", 14, faible, false), ligne(4));
                ConnectivityManager cm = a.getSystemService(ConnectivityManager.class);
                if (cm != null && cm.isActiveNetworkMetered()) {
                    c.addView(texte("Vous êtes sur les données mobiles : le Wi-Fi est conseillé.", 14, accent(), false), ligne(10));
                }
                if (!annonce.notes.isEmpty()) {
                    c.addView(texte("Nouveautés", 15, fort, true), ligne(20));
                    c.addView(nouveautes(annonce.notes, faible), ligne(10));
                }
                principal = bouton("Mettre à jour", true, false);
                principal.setOnClickListener(v -> telecharger());
                second = bouton("Plus tard", false, false);
                second.setOnClickListener(v -> plusTard());
                break;
            }
            case TELECHARGE: {
                c.addView(etiquette("Mise à jour", accent()));
                c.addView(texte("Téléchargement de Ragoria " + annonce.version, 22, fort, true), ligne(6));
                barre = barreProgres(recu == 0);
                barre.setProgress((int) (recu * 1000 / Math.max(1, annonce.taille)));
                c.addView(barre, ligne(22));
                avancement = texte(recu == 0 ? "Connexion au site Ragoria…" : Annonce.progression(recu, annonce.taille), 14, faible, false);
                avancement.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
                c.addView(avancement, ligne(10));
                c.addView(texte("Continuez à utiliser Ragoria : ce panneau reviendra quand la mise à jour sera prête.", 14, faible, false), ligne(14));
                principal = bouton("Masquer", false, false);
                principal.setOnClickListener(v -> cacher());
                second = bouton("Annuler le téléchargement", false, false);
                second.setBackground(null);
                second.setTextColor(faible);
                second.setOnClickListener(v -> annuler());
                break;
            }
            case VERIFIE: {
                c.addView(etiquette("Mise à jour", accent()));
                c.addView(texte("Vérification…", 22, fort, true), ligne(6));
                c.addView(barreProgres(true), ligne(22));
                c.addView(texte("Empreinte du fichier et signature d'Archivexa.", 14, faible, false), ligne(10));
                break;
            }
            case AUTORISER: {
                c.addView(etiquette("Une seule fois", accent()));
                c.addView(texte("Autoriser les mises à jour", 22, fort, true), ligne(6));
                c.addView(texte("Pour installer ses mises à jour, Ragoria a besoin de votre accord. Touchez « Autoriser », "
                        + "activez « Autoriser depuis cette source », puis revenez : l'installation continuera.", 15, faible, false), ligne(10));
                principal = bouton("Autoriser", true, false);
                principal.setOnClickListener(v -> autoriser());
                second = bouton("Plus tard", false, false);
                second.setOnClickListener(v -> cacher());
                break;
            }
            case PRET: {
                c.addView(etiquette("Prête", accent()));
                c.addView(texte("Ragoria " + annonce.version + " est prête", 22, fort, true), ligne(6));
                c.addView(texte("Fichier vérifié, signé par Archivexa. Android vous demandera de confirmer, puis Ragoria "
                        + "s'ouvrira sur la nouvelle version. Vos réglages et votre connexion sont conservés.", 15, faible, false), ligne(10));
                principal = bouton("Installer maintenant", true, false);
                principal.setOnClickListener(v -> installer());
                second = bouton("Plus tard", false, false);
                second.setOnClickListener(v -> cacher());
                break;
            }
            case INSTALLE: {
                c.addView(etiquette("Installation", accent()));
                c.addView(texte("Installation en cours…", 22, fort, true), ligne(6));
                c.addView(barreProgres(true), ligne(22));
                c.addView(texte("Ragoria va redémarrer.", 14, faible, false), ligne(10));
                break;
            }
            case ERREUR: {
                c.addView(etiquette("Mise à jour", ROUGE));
                c.addView(texte("La mise à jour n'a pas abouti", 22, fort, true), ligne(6));
                c.addView(texte(erreur == null ? "Réessayez dans un instant." : erreur, 15, faible, false), ligne(10));
                principal = bouton("Réessayer", true, false);
                principal.setOnClickListener(v -> {
                    if (pret != null) installer();
                    else if (annonce != null) telecharger();
                    else rechercher(true);
                });
                second = bouton("Fermer", false, false);
                second.setOnClickListener(v -> cacher());
                break;
            }
            case A_JOUR: {
                String notes = MiseAJour.prefs(a).getString(MiseAJour.P_NOTES, "");
                c.addView(etiquette("C'est fait", accent()));
                c.addView(texte("Ragoria est à jour", 26, fort, true), ligne(6));
                c.addView(texte("Version " + versionActuelle + ". Voici ce qui change :", 14, faible, false), ligne(4));
                List<String> l = notes == null || notes.isEmpty() ? java.util.Collections.emptyList() : Arrays.asList(notes.split("\n"));
                if (!l.isEmpty()) c.addView(nouveautes(l, faible), ligne(16));
                MiseAJour.prefs(a).edit().remove(MiseAJour.P_NOTES).remove(MiseAJour.P_NOTES_CODE).apply();
                principal = bouton("Continuer", true, false);
                principal.setOnClickListener(v -> cacher());
                break;
            }
            case NOTIFS: {
                c.addView(etiquette("Nouvelles versions", accent()));
                c.addView(texte("Être prévenu des nouvelles versions ?", 22, fort, true), ligne(6));
                c.addView(texte("Ragoria vous envoie une notification quand une nouvelle version est prête, avec ce qu'elle "
                        + "apporte. Rien d'autre, jamais de publicité. Vous pourrez changer d'avis dans « À propos ».", 15, faible, false), ligne(10));
                principal = bouton("Me prévenir", true, false);
                principal.setOnClickListener(v -> {
                    cacher();
                    demanderNotifications();
                });
                second = bouton("Pas maintenant", false, false);
                second.setOnClickListener(v -> {
                    MiseAJour.prefs(a).edit().putBoolean(MiseAJour.P_NOTIFS, false).apply();
                    cacher();
                });
                break;
            }
            default:
                return;
        }
        if (principal != null) c.addView(principal, ligne(26));
        if (second != null) c.addView(second, ligne(10));
        montrerContenu(c);
    }

    private void montrerContenu(View contenu) {
        boolean nouveau = voile == null;
        if (nouveau) construireVoile();
        View ancien = carte.getChildCount() > 1 ? carte.getChildAt(1) : null;
        if (ancien != null) carte.removeView(ancien);
        contenu.setAlpha(nouveau ? 1f : 0f);
        carte.addView(contenu);
        if (!nouveau) contenu.animate().alpha(1f).setDuration(200).start();
        contenu.announceForAccessibility(((TextView) ((LinearLayout) contenu).getChildAt(1)).getText());
        if (nouveau) {
            voile.setAlpha(0f);
            voile.animate().alpha(1f).setDuration(220).start();
            carte.post(() -> {
                carte.setTranslationY(carte.getHeight() + dp(24));
                carte.animate().translationY(0).setDuration(340).setInterpolator(new PathInterpolator(0.2f, 0f, 0f, 1f)).start();
            });
        }
    }

    private void construireVoile() {
        voile = new FrameLayout(a);
        voile.setBackgroundColor(0x8C000000);
        voile.setClickable(true);
        voile.setOnClickListener(v -> cacher());
        carte = new LinearLayout(a);
        carte.setOrientation(LinearLayout.VERTICAL);
        carte.setClickable(true); // un toucher sur la carte ne ferme pas le panneau
        GradientDrawable g = new GradientDrawable();
        g.setColor(sombre() ? 0xFF1B1B1E : 0xFFFFFFFF);
        float r = dp(26);
        g.setCornerRadii(new float[] {r, r, r, r, 0, 0, 0, 0});
        carte.setBackground(g);
        carte.setElevation(dp(12));
        carte.setPadding(dp(24), dp(10), dp(24), dp(24));
        View poignee = new View(a);
        poignee.setBackground(fond(sombre() ? 0xFF3A3A40 : 0xFFD6D7DB, 0, 2));
        LinearLayout.LayoutParams pp = new LinearLayout.LayoutParams(dp(40), dp(4));
        pp.gravity = Gravity.CENTER_HORIZONTAL;
        pp.bottomMargin = dp(18);
        carte.addView(poignee, pp);
        FrameLayout.LayoutParams pc = new FrameLayout.LayoutParams(Math.min(dp(560), a.getResources().getDisplayMetrics().widthPixels),
                ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL);
        voile.addView(carte, pc);
        racine.addView(voile, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
    }

    private void cacher() {
        if (voile == null) return;
        View v = voile;
        View c = carte;
        voile = null;
        carte = null;
        barre = null;
        avancement = null;
        if (!enTelechargement && etat != Etat.PRET && etat != Etat.AUTORISER) etat = Etat.AUCUN;
        c.animate().translationY(c.getHeight() + dp(24)).setDuration(240).setInterpolator(new DecelerateInterpolator()).start();
        v.animate().alpha(0f).setDuration(240).withEndAction(() -> racine.removeView(v)).start();
    }

    /** Un téléchargement terminé pendant que l'on était ailleurs : le panneau revient. */
    void siPretMontrer() {
        if (voile == null && apropos == null && (etat == Etat.PRET || etat == Etat.AUTORISER) && hote.libre()) afficher(etat);
    }

    // ================================================================== écran « À propos »

    void ouvrirAPropos() {
        if (apropos != null) return;
        if (voile != null) cacher();
        hote.barresArdoise(true);
        ScrollView defile = new ScrollView(a);
        defile.setFillViewport(true);
        defile.setBackgroundColor(ARDOISE);
        defile.setClickable(true);
        LinearLayout col = new LinearLayout(a);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setPadding(dp(20), dp(12), dp(20), dp(32));
        defile.addView(col);

        TextView fermer = texte("←  Retour", 16, CRAIE, true);
        fermer.setPadding(dp(4), dp(12), dp(12), dp(12));
        fermer.setContentDescription("Retour");
        fermer.setOnClickListener(v -> fermerAPropos());
        col.addView(fermer, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, dp(48)));

        ImageView logo = new ImageView(a);
        logo.setImageResource(R.drawable.wordmark_craie);
        logo.setAdjustViewBounds(true);
        logo.setContentDescription("Ragoria");
        LinearLayout.LayoutParams pl = new LinearLayout.LayoutParams(dp(170), ViewGroup.LayoutParams.WRAP_CONTENT);
        pl.topMargin = dp(18);
        pl.leftMargin = -dp(8);
        col.addView(logo, pl);
        col.addView(texte("Version " + MiseAJour.versionActuelle(a) + " (" + MiseAJour.codeActuel(a) + ") · Android", 14, GRIS, false), ligne(10));

        // Mises à jour
        LinearLayout maj = section(col, "Mises à jour");
        statutAPropos = texte("", 15, CRAIE, false);
        statutAPropos.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        maj.addView(statutAPropos);
        actionAPropos = bouton("Rechercher une mise à jour", false, true);
        maj.addView(actionAPropos, ligne(14));
        View sep = new View(a);
        sep.setBackgroundColor(0xFF26262A);
        LinearLayout.LayoutParams ps = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(1));
        ps.topMargin = dp(18);
        maj.addView(sep, ps);
        LinearLayout rangee = new LinearLayout(a);
        rangee.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout txt = new LinearLayout(a);
        txt.setOrientation(LinearLayout.VERTICAL);
        txt.addView(texte("Me prévenir des nouvelles versions", 15, CRAIE, true));
        txt.addView(texte("Une notification, avec les nouveautés.", 13, GRIS, false));
        rangee.addView(txt, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        interrupteur = new Switch(a);
        interrupteur.setThumbTintList(new ColorStateList(new int[][] {{android.R.attr.state_checked}, {}}, new int[] {OR, 0xFFB9BAC1}));
        interrupteur.setTrackTintList(new ColorStateList(new int[][] {{android.R.attr.state_checked}, {}}, new int[] {0x80F4F4F5, 0xFF3A3A40}));
        interrupteur.setChecked(MiseAJour.notificationsAutorisees(a));
        interrupteur.setContentDescription("Me prévenir des nouvelles versions");
        interrupteur.setOnClickListener(v -> {
            if (interrupteur.isChecked()) {
                demanderNotifications();
                // cochée seulement si les notifications sont vraiment permises (sinon : après la réponse d'Android)
                interrupteur.setChecked(MiseAJour.notificationsAutorisees(a));
            } else {
                MiseAJour.prefs(a).edit().putBoolean(MiseAJour.P_NOTIFS, false).apply();
            }
        });
        rangee.addView(interrupteur);
        rangee.setOnClickListener(v -> interrupteur.performClick());
        maj.addView(rangee, ligne(14));

        // Serveur
        LinearLayout srv = section(col, "Serveur");
        String s = hote.serveur();
        srv.addView(texte(s == null || s.isEmpty() ? "Aucun serveur choisi" : Uri.parse(s).getHost(), 15, CRAIE, false));
        Button changer = bouton("Changer de serveur", false, true);
        changer.setOnClickListener(v -> {
            fermerAPropos();
            hote.changerServeur();
        });
        srv.addView(changer, ligne(14));

        // Licences
        LinearLayout lic = section(col, "Logiciels libres inclus");
        String[][] l = {
                {"Vosk et Kaldi", "Apache 2.0 — reconnaissance de la parole"},
                {"Modèle vosk-model-small-fr-0.22", "Apache 2.0"},
                {"JNA", "Apache 2.0"},
                {"Tesseract4Android, Tesseract", "Apache 2.0 — lecture du texte des scans"},
                {"Leptonica", "BSD 2 clauses"},
                {"libjpeg-turbo", "IJG et BSD"},
                {"libpng", "licence libpng"},
                {"tessdata_best (fra, eng), pdf.ttf", "Apache 2.0"},
        };
        for (String[] x : l) {
            lic.addView(texte(x[0], 14, CRAIE, true), ligne(lic.getChildCount() == 0 ? 0 : 10));
            lic.addView(texte(x[1], 13, GRIS, false));
        }
        TextView pied = texte("Ragoria · Archivexa. Vos documents restent sur le serveur de votre organisation.", 12, 0xFF8F9099, false);
        pied.setGravity(Gravity.CENTER);
        col.addView(pied, ligne(28));

        actionAPropos.setOnClickListener(v -> {
            if (annonce == null) rechercher(true);
            else if (enTelechargement) afficher(Etat.TELECHARGE);
            else if (pret != null) afficher(MiseAJour.peutInstaller(a) ? Etat.PRET : Etat.AUTORISER);
            else afficher(Etat.PROPOSE);
        });
        majAPropos();

        apropos = defile;
        defile.setAlpha(0f);
        defile.setTranslationX(dp(24));
        racine.addView(defile, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        defile.animate().alpha(1f).translationX(0).setDuration(260).setInterpolator(new PathInterpolator(0.2f, 0f, 0f, 1f)).start();
    }

    private LinearLayout section(LinearLayout col, String titre) {
        col.addView(etiquette(titre, OR), ligne(30));
        LinearLayout s = new LinearLayout(a);
        s.setOrientation(LinearLayout.VERTICAL);
        s.setBackground(fond(0xFF1B1B1E, 0xFF262626, 18));
        s.setPadding(dp(18), dp(16), dp(18), dp(18));
        col.addView(s, ligne(10));
        return s;
    }

    private void majAPropos() {
        if (apropos == null && statutAPropos == null) return;
        if (statutAPropos == null || actionAPropos == null) return;
        if (interrupteur != null) interrupteur.setChecked(MiseAJour.notificationsAutorisees(a));
        actionAPropos.setEnabled(!recherche);
        if (recherche) {
            statutAPropos.setText("Recherche d'une nouvelle version…");
            statutAPropos.setTextColor(GRIS);
            actionAPropos.setText("Recherche…");
            return;
        }
        if (annonce != null) {
            statutAPropos.setTextColor(OR);
            if (enTelechargement) {
                statutAPropos.setText("Téléchargement de la " + annonce.version + " · " + Annonce.progression(recu, annonce.taille));
                actionAPropos.setText("Voir le téléchargement");
            } else if (pret != null) {
                statutAPropos.setText("Ragoria " + annonce.version + " est prête à installer.");
                actionAPropos.setText("Installer la " + annonce.version);
            } else {
                statutAPropos.setText("Ragoria " + annonce.version + " est disponible (" + Annonce.taille(annonce.taille) + ").");
                actionAPropos.setText("Mettre à jour vers la " + annonce.version);
            }
            styleAction(true);
            return;
        }
        long t = MiseAJour.prefs(a).getLong(MiseAJour.P_VERIF, 0);
        statutAPropos.setTextColor(CRAIE);
        long maintenant = System.currentTimeMillis();
        String quand = maintenant - t < 60_000 ? "à l'instant"
                : DateUtils.getRelativeTimeSpanString(t, maintenant, DateUtils.MINUTE_IN_MILLIS).toString().toLowerCase(java.util.Locale.FRANCE);
        statutAPropos.setText(t == 0 ? "Pas encore vérifié." : "Ragoria est à jour. Vérifié " + quand + ".");
        actionAPropos.setText("Rechercher une mise à jour");
        styleAction(false);
    }

    private void styleAction(boolean principal) {
        actionAPropos.setTextColor(principal ? ARDOISE : CRAIE);
        actionAPropos.setBackground(principal ? fond(OR, 0, 14) : fond(Color.TRANSPARENT, TRAIT, 14));
    }

    private void fermerAPropos() {
        View v = apropos;
        if (v == null) return;
        apropos = null;
        statutAPropos = null;
        actionAPropos = null;
        interrupteur = null;
        hote.barresArdoise(false);
        v.animate().alpha(0f).translationX(dp(24)).setDuration(200).withEndAction(() -> racine.removeView(v)).start();
    }
}
