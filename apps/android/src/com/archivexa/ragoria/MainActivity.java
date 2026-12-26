// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
package com.archivexa.ragoria;

import android.Manifest;
import android.app.Activity;
import android.app.DownloadManager;
import android.content.ActivityNotFoundException;
import android.content.BroadcastReceiver;
import android.content.ClipData;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.content.res.Configuration;
import android.database.Cursor;
import android.graphics.Color;
import android.graphics.Insets;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.os.Handler;
import android.os.Looper;
import android.provider.MediaStore;
import android.text.InputType;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.inputmethod.EditorInfo;
import android.view.inputmethod.InputMethodManager;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.MimeTypeMap;
import android.webkit.PermissionRequest;
import android.webkit.ServiceWorkerClient;
import android.webkit.ServiceWorkerController;
import android.webkit.URLUtil;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebStorage;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import java.io.File;
import org.json.JSONException;
import org.json.JSONObject;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Ragoria pour Android (ADR-0050) : l'interface du serveur Ragoria de l'organisation, dans un
 * affichage web restreint à ce seul serveur, avec ce que le téléphone apporte : appareil photo,
 * fichiers, téléchargements, micro, « Partager vers Ragoria ». ADR-0051 : conversation vocale et
 * scanner sur le téléphone (Voix, ScanActivity). ADR-0052 : mise à jour dans l'application et
 * notification des nouvelles versions (PanneauMaj, MiseAJour, VerifJob).
 */
public final class MainActivity extends Activity {
    private static final String PREFS = "ragoria";
    private static final String CLE_SERVEUR = "serveur";
    /**
     * Démonstration : d'abord le relais vercel.app (résolu par tous les DNS, y compris ceux des
     * opérateurs qui ignorent le domaine d'hébergement), puis l'adresse directe en secours.
     */
    static final String[] DEMOS = {"https://ragoria-demo.vercel.app", "https://ragoria.go.altare.global"};
    private static final int REQ_FICHIERS = 1;
    private static final int REQ_MICRO = 2;
    private static final int REQ_SCAN = 3;
    private static final int REQ_MICRO_NATIF = 4;

    private static final int ARDOISE = 0xFF0F0F11;
    private static final int OR = 0xFFF4F4F5;
    private static final int CRAIE = 0xFFF4F4F5;
    private static final int GRIS = 0xFF9C9DA5;
    private static final int TRAIT = 0xFF3A3A40;

    private final ExecutorService fond = Executors.newSingleThreadExecutor();
    private final Handler ui = new Handler(Looper.getMainLooper());
    private final Partage partage = new Partage();
    private final Set<Long> aOuvrir = new HashSet<>();

    private FrameLayout racine;
    private WebView web;
    private View accueil;
    private View erreur;
    private View demarrage;
    private String serveur;
    private ValueCallback<Uri[]> rappelFichiers;
    private Uri photo;
    private PermissionRequest demandeMicro;
    private int couleurBarres;
    private boolean pageChargee;
    private Voix voix;
    /** PDF scanné en attente d'être repris par « Mes documents » (JSON), ou null. */
    private String scanEnAttente;
    private PanneauMaj maj;
    /** Notification « nouvelle version » touchée alors que l'application était fermée. */
    private boolean majDemandee;
    private boolean premiereVerification = true;

    // ------------------------------------------------------------------ cycle de vie

    @Override
    protected void onCreate(Bundle etat) {
        super.onCreate(etat);
        racine = new FrameLayout(this);
        setContentView(racine);
        appliquerBarres(nuit() ? 0xFF09090A : 0xFFFAFAFA);
        installerMarges();
        nettoyerPhotos();
        nettoyerScans();
        registrerTelechargements();
        voix = new Voix(this, this::emettre);
        voix.preparerLecture();
        maj = new PanneauMaj(this, racine, new HoteMaj());
        maj.demarrer();
        serveur = getSharedPreferences(PREFS, MODE_PRIVATE).getString(CLE_SERVEUR, null);
        Intent i = getIntent();
        if (MiseAJour.ACTION_OUVRIR.equals(i.getAction())) {
            majDemandee = true;
            MiseAJour.effacerNotification(this);
        }
        if (Partage.estPartage(i)) recevoirPartage(i);
        else if (serveur == null) montrerAccueil(false);
        else {
            String retour = retourAccord(i);
            ouvrir(retour == null ? "/" : retour);
        }
    }

    /** Accord donné dans le navigateur (ADR-0096) : page du serveur qui termine la connexion, ou null. */
    private String retourAccord(Intent i) {
        if (!Intent.ACTION_VIEW.equals(i.getAction())) return null;
        String chemin = Retour.chemin(i.getDataString());
        i.setData(null); // le billet ne sert qu'une fois : une rotation ou un rappel ne le rejoue pas
        return chemin;
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        if (MiseAJour.ACTION_OUVRIR.equals(intent.getAction()) && !pageChargee) {
            majDemandee = true;
            MiseAJour.effacerNotification(this);
            return;
        }
        if (maj.surIntent(intent)) return;
        if (Partage.estPartage(intent)) recevoirPartage(intent);
        String retour = serveur == null ? null : retourAccord(intent);
        if (retour != null) ouvrir(retour);
    }

    @Override
    protected void onPause() {
        super.onPause();
        CookieManager.getInstance().flush();
        // Le micro ne reste jamais ouvert, ni la lecture en cours, quand l'application passe derrière.
        voix.annuler();
        voix.arreterLecture();
        if (web != null) web.onPause();
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (web != null) web.onResume();
        maj.surReprise();
    }

    @Override
    protected void onDestroy() {
        try {
            unregisterReceiver(finTelechargement);
        } catch (IllegalArgumentException ignore) {
            // pas enregistré
        }
        fond.shutdownNow();
        voix.liberer();
        maj.liberer();
        if (web != null) web.destroy();
        super.onDestroy();
    }

    @Override
    public void onConfigurationChanged(Configuration c) {
        super.onConfigurationChanged(c);
        if (accueil != null || erreur != null) appliquerBarres(ARDOISE);
    }

    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {
        if (maj.retour()) return;
        if (accueil != null && serveur != null && web != null) {
            fermer(accueil);
            accueil = null;
            appliquerBarres(couleurBarres);
            return;
        }
        if (accueil == null && erreur == null && web != null && web.canGoBack()) {
            web.goBack();
            return;
        }
        super.onBackPressed();
    }

    private boolean nuit() {
        return (getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK) == Configuration.UI_MODE_NIGHT_YES;
    }

    private int dp(float v) {
        return Math.round(TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v, getResources().getDisplayMetrics()));
    }

    // ------------------------------------------------------------------ barres système et marges

    /** Android 15 dessine sous les barres : on laisse la place des barres et du clavier. */
    private void installerMarges() {
        if (Build.VERSION.SDK_INT >= 30) {
            getWindow().setDecorFitsSystemWindows(false);
            racine.setOnApplyWindowInsetsListener((v, insets) -> {
                Insets b = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                v.setPadding(b.left, b.top, b.right, b.bottom);
                return WindowInsets.CONSUMED;
            });
        }
    }

    /** Couleur de la barre d'état et de navigation : celle de l'en-tête de Ragoria (thème clair ou sombre). */
    @SuppressWarnings("deprecation")
    private void appliquerBarres(int couleur) {
        boolean clair = (0.299 * Color.red(couleur) + 0.587 * Color.green(couleur) + 0.114 * Color.blue(couleur)) > 150;
        racine.setBackgroundColor(couleur);
        Window w = getWindow();
        if (Build.VERSION.SDK_INT >= 30) {
            w.setStatusBarColor(Color.TRANSPARENT);
            w.setNavigationBarColor(Color.TRANSPARENT);
            WindowInsetsController c = w.getInsetsController();
            if (c != null) {
                int masque = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
                c.setSystemBarsAppearance(clair ? masque : 0, masque);
            }
        } else {
            w.setStatusBarColor(couleur);
            w.setNavigationBarColor(couleur);
            int f = w.getDecorView().getSystemUiVisibility();
            int masque = View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR;
            w.getDecorView().setSystemUiVisibility(clair ? f | masque : f & ~masque);
        }
    }

    // ------------------------------------------------------------------ écran « Votre serveur »

    private GradientDrawable fond(int couleur, int trait, float rayon) {
        GradientDrawable g = new GradientDrawable();
        g.setColor(couleur);
        g.setCornerRadius(dp(rayon));
        if (trait != 0) g.setStroke(dp(1), trait);
        return g;
    }

    private TextView texte(String s, float taille, int couleur, boolean gras) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, taille);
        t.setTextColor(couleur);
        t.setLineSpacing(0, 1.25f);
        if (gras) t.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        return t;
    }

    private Button bouton(String s, boolean principal) {
        Button b = new Button(this);
        b.setText(s);
        b.setAllCaps(false);
        b.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16);
        b.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        b.setTextColor(principal ? ARDOISE : CRAIE);
        b.setBackground(principal ? fond(OR, 0, 14) : fond(Color.TRANSPARENT, TRAIT, 14));
        b.setStateListAnimator(null);
        b.setMinHeight(dp(52));
        return b;
    }

    private LinearLayout.LayoutParams ligne(int haut) {
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        p.topMargin = dp(haut);
        return p;
    }

    private void montrerAccueil(boolean changement) {
        if (accueil != null) return;
        if (erreur != null) {
            fermer(erreur);
            erreur = null;
        }
        appliquerBarres(ARDOISE);
        ScrollView defile = new ScrollView(this);
        defile.setFillViewport(true);
        defile.setBackgroundColor(ARDOISE);
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setGravity(Gravity.CENTER_VERTICAL);
        col.setPadding(dp(28), dp(40), dp(28), dp(28));
        defile.addView(col, new ScrollView.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        ImageView logo = new ImageView(this);
        logo.setImageResource(R.drawable.wordmark_craie);
        logo.setAdjustViewBounds(true);
        logo.setContentDescription("Ragoria");
        LinearLayout.LayoutParams pl = new LinearLayout.LayoutParams(dp(190), ViewGroup.LayoutParams.WRAP_CONTENT);
        pl.leftMargin = -dp(10);
        col.addView(logo, pl);

        col.addView(texte(changement ? "Changer de serveur" : "Vos documents répondent.", 28, CRAIE, true), ligne(28));
        col.addView(texte("Saisissez l'adresse du serveur Ragoria de votre organisation. Vos documents y restent : "
                + "le téléphone affiche les réponses, il ne garde aucune copie.", 15, GRIS, false), ligne(10));

        TextView etiquette = texte("Adresse du serveur", 13, GRIS, true);
        col.addView(etiquette, ligne(30));
        EditText adresse = new EditText(this);
        adresse.setHint("ragoria.votre-organisation.com");
        adresse.setHintTextColor(0xFF8F9099);
        adresse.setTextColor(CRAIE);
        adresse.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16);
        adresse.setSingleLine(true);
        adresse.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        adresse.setImeOptions(EditorInfo.IME_ACTION_GO);
        adresse.setBackground(fond(0xFF1B1B1E, TRAIT, 14));
        adresse.setPadding(dp(16), dp(14), dp(16), dp(14));
        adresse.setContentDescription("Adresse du serveur");
        if (changement && serveur != null) adresse.setText(serveur);
        col.addView(adresse, ligne(8));

        TextView message = texte("", 14, 0xFFF2716B, false);
        message.setVisibility(View.GONE);
        message.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        col.addView(message, ligne(10));

        Button continuer = bouton("Continuer", true);
        col.addView(continuer, ligne(18));

        LinearLayout sep = new LinearLayout(this);
        sep.setGravity(Gravity.CENTER_VERTICAL);
        View t1 = new View(this);
        t1.setBackgroundColor(0xFF26262A);
        View t2 = new View(this);
        t2.setBackgroundColor(0xFF26262A);
        TextView ou = texte("ou", 13, 0xFF8F9099, false);
        ou.setPadding(dp(12), 0, dp(12), 0);
        sep.addView(t1, new LinearLayout.LayoutParams(0, dp(1), 1));
        sep.addView(ou);
        sep.addView(t2, new LinearLayout.LayoutParams(0, dp(1), 1));
        col.addView(sep, ligne(22));

        Button demo = bouton("Essayer la démonstration", false);
        col.addView(demo, ligne(22));

        TextView note = texte("Connexion chiffrée uniquement (https). Ragoria · Archivexa", 12, 0xFF8F9099, false);
        note.setGravity(Gravity.CENTER);
        col.addView(note, ligne(28));

        Runnable valider = () -> {
            String origine;
            try {
                origine = Serveur.origine(adresse.getText().toString());
            } catch (Serveur.Refus r) {
                message.setText(r.getMessage());
                message.setVisibility(View.VISIBLE);
                return;
            }
            verifierPuisOuvrir(new String[] {origine}, continuer, demo, message, adresse);
        };
        continuer.setOnClickListener(v -> valider.run());
        adresse.setOnEditorActionListener((v, action, ev) -> {
            if (action == EditorInfo.IME_ACTION_GO || (ev != null && ev.getKeyCode() == KeyEvent.KEYCODE_ENTER)) {
                valider.run();
                return true;
            }
            return false;
        });
        demo.setOnClickListener(v -> verifierPuisOuvrir(DEMOS, continuer, demo, message, adresse));

        accueil = defile;
        montrer(defile);
    }

    private void verifierPuisOuvrir(String[] origines, Button continuer, Button demo, TextView message, EditText adresse) {
        boolean estDemo = origines.length > 1;
        Button actif = estDemo ? demo : continuer;
        CharSequence libelle = actif.getText();
        continuer.setEnabled(false);
        demo.setEnabled(false);
        actif.setText(estDemo ? "Connexion à la démonstration…" : "Vérification…");
        message.setVisibility(View.GONE);
        InputMethodManager imm = (InputMethodManager) getSystemService(INPUT_METHOD_SERVICE);
        if (imm != null) imm.hideSoftInputFromWindow(adresse.getWindowToken(), 0);
        fond.execute(() -> {
            String refus = null;
            String retenue = null;
            // Chaque adresse a droit à deux essais : un réseau mobile qui se réveille rate souvent le premier.
            for (String origine : origines) {
                for (int essai = 0; essai < 2 && retenue == null; essai++) {
                    try {
                        Serveur.verifier(origine);
                        retenue = origine;
                    } catch (Serveur.Refus r) {
                        if (refus == null) refus = r.getMessage();
                        if (essai == 0) {
                            try {
                                Thread.sleep(1200);
                            } catch (InterruptedException e) {
                                Thread.currentThread().interrupt();
                                break;
                            }
                        }
                    }
                }
                if (retenue != null) break;
            }
            String r = refus;
            String ok = retenue;
            ui.post(() -> {
                if (isFinishing() || isDestroyed()) return;
                continuer.setEnabled(true);
                demo.setEnabled(true);
                actif.setText(libelle);
                if (ok == null) {
                    message.setText(estDemo
                            ? "La démonstration est injoignable pour l'instant. Vérifiez votre connexion internet "
                                    + "(données mobiles ou Wi-Fi), puis réessayez."
                            : r);
                    message.setVisibility(View.VISIBLE);
                    return;
                }
                enregistrerServeur(ok);
                fermer(accueil);
                accueil = null;
                ouvrir(partage.present() ? "/partager?android=1" : "/");
            });
        });
    }

    /** Nouveau serveur : rien de l'ancien ne reste (session, stockage, cache). */
    private void enregistrerServeur(String origine) {
        if (serveur != null && !serveur.equals(origine)) {
            CookieManager.getInstance().removeAllCookies(null);
            WebStorage.getInstance().deleteAllData();
            if (web != null) {
                web.clearCache(true);
                web.clearHistory();
            }
        }
        serveur = origine;
        SharedPreferences.Editor e = getSharedPreferences(PREFS, MODE_PRIVATE).edit();
        e.putString(CLE_SERVEUR, origine).apply();
    }

    private void montrer(View v) {
        v.setAlpha(0f);
        racine.addView(v, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        v.animate().alpha(1f).setDuration(220).start();
    }

    private void fermer(View v) {
        if (v == null) return;
        v.animate().alpha(0f).setDuration(180).withEndAction(() -> racine.removeView(v)).start();
    }

    // ------------------------------------------------------------------ écran « serveur injoignable »

    private void montrerErreur() {
        if (erreur != null || accueil != null) return;
        appliquerBarres(ARDOISE);
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setGravity(Gravity.CENTER_VERTICAL);
        col.setBackgroundColor(ARDOISE);
        col.setPadding(dp(28), dp(28), dp(28), dp(28));
        col.setClickable(true);
        col.addView(texte("Pas de connexion au serveur", 26, CRAIE, true));
        col.addView(texte("Ragoria n'arrive pas à joindre " + Uri.parse(serveur).getHost()
                + ". Vérifiez votre connexion internet, puis réessayez.", 15, GRIS, false), ligne(10));
        Button reessayer = bouton("Réessayer", true);
        Button changer = bouton("Changer de serveur", false);
        col.addView(reessayer, ligne(28));
        col.addView(changer, ligne(12));
        reessayer.setOnClickListener(v -> {
            fermer(erreur);
            erreur = null;
            appliquerBarres(couleurBarres);
            if (web != null) web.reload();
        });
        changer.setOnClickListener(v -> {
            fermer(erreur);
            erreur = null;
            montrerAccueil(true);
        });
        erreur = col;
        montrer(col);
    }

    // ------------------------------------------------------------------ affichage web

    private boolean memeOrigine(Uri u) {
        if (u == null || serveur == null) return false;
        Uri s = Uri.parse(serveur);
        return "https".equals(u.getScheme()) && s.getHost() != null && s.getHost().equalsIgnoreCase(u.getHost()) && s.getPort() == u.getPort();
    }

    private void ouvrir(String chemin) {
        if (web == null) creerWeb();
        pageChargee = false;
        montrerDemarrage();
        web.loadUrl(serveur + chemin);
    }

    /**
     * Ouverture (ADR-0112) : le nom en gris clair, au centre. La page le reprend à la même place, à la même taille, et le
     * remplit d'encre. Une phrase ne vient que si le serveur se fait attendre.
     */
    private void montrerDemarrage() {
        if (demarrage != null) return;
        FrameLayout f = new FrameLayout(this);
        boolean sombre = nuit();
        f.setBackgroundColor(sombre ? 0xFF0B0B0C : 0xFFFFFFFF);
        ImageView logo = new ImageView(this);
        logo.setImageResource(sombre ? R.drawable.wordmark_craie : R.drawable.wordmark_encre);
        logo.setAdjustViewBounds(true);
        logo.setContentDescription("Ouverture de Ragoria");
        logo.setAlpha(sombre ? 0.22f : 0.14f);
        f.addView(logo, new FrameLayout.LayoutParams(dp(176), ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.CENTER));
        TextView attente = texte("Encore un instant…", 13, sombre ? 0xFF8F9099 : 0xFF6B6C74, false);
        FrameLayout.LayoutParams pa = new FrameLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.CENTER);
        pa.topMargin = dp(92);
        f.addView(attente, pa);
        attente.setAlpha(0f);
        attente.animate().alpha(1f).setStartDelay(3000).setDuration(300).start();
        f.setClickable(true);
        demarrage = f;
        racine.addView(f, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
    }

    private void cacherDemarrage() {
        if (demarrage == null) return;
        View d = demarrage;
        demarrage = null;
        fermer(d);
    }

    private String version() {
        try {
            return getPackageManager().getPackageInfo(getPackageName(), 0).versionName;
        } catch (PackageManager.NameNotFoundException e) {
            return "0";
        }
    }

    private void creerWeb() {
        web = new WebView(this);
        couleurBarres = nuit() ? 0xFF09090A : 0xFFFAFAFA;
        web.setBackgroundColor(nuit() ? 0xFF0B0B0C : 0xFFFFFFFF);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setGeolocationEnabled(false);
        s.setSupportMultipleWindows(false);
        s.setJavaScriptCanOpenWindowsAutomatically(false);
        s.setMediaPlaybackRequiresUserGesture(true);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setUserAgentString(s.getUserAgentString() + " RagoriaAndroid/" + version());
        CookieManager cm = CookieManager.getInstance();
        cm.setAcceptCookie(true);
        cm.setAcceptThirdPartyCookies(web, false);
        web.addJavascriptInterface(new Pont(), "RagoriaAndroid");
        web.setWebViewClient(new Client());
        web.setWebChromeClient(new Chrome());
        web.setDownloadListener(this::telecharger);
        ServiceWorkerController.getInstance().setServiceWorkerClient(new ServiceWorkerClient() {
            @Override
            public WebResourceResponse shouldInterceptRequest(WebResourceRequest r) {
                return memeOrigine(r.getUrl()) ? partage.repondre(MainActivity.this, r.getUrl().getPath()) : null;
            }
        });
        racine.addView(web, 0, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
    }

    private final class Client extends WebViewClient {
        @Override
        public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
            Uri u = r.getUrl();
            if ("ragoria".equals(u.getScheme())) {
                if ("serveur".equals(u.getHost())) montrerAccueil(true);
                else if ("a-propos".equals(u.getHost())) maj.ouvrirAPropos();
                return true;
            }
            if (memeOrigine(u)) return false;
            // Tout le reste (site d'Archivexa, courriel, téléphone…) s'ouvre hors de l'application.
            String sc = u.getScheme() == null ? "" : u.getScheme().toLowerCase(Locale.ROOT);
            if (sc.equals("https") || sc.equals("http") || sc.equals("mailto") || sc.equals("tel")) {
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, u).addCategory(Intent.CATEGORY_BROWSABLE));
                } catch (ActivityNotFoundException e) {
                    Toast.makeText(MainActivity.this, "Aucune application pour ouvrir ce lien.", Toast.LENGTH_SHORT).show();
                }
            }
            return true;
        }

        @Override
        public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
            return memeOrigine(r.getUrl()) ? partage.repondre(MainActivity.this, r.getUrl().getPath()) : null;
        }

        @Override
        public void onPageCommitVisible(WebView v, String url) {
            cacherDemarrage(); // la page montre déjà le même nom
        }

        @Override
        public void onPageFinished(WebView v, String url) {
            if (!pageChargee) {
                pageChargee = true;
                cacherDemarrage();
                // Mise à jour (ADR-0052) : une fois par lancement, quand l'interface est affichée.
                if (majDemandee) {
                    majDemandee = false;
                    premiereVerification = false;
                    maj.surIntent(new Intent(MiseAJour.ACTION_OUVRIR));
                } else if (premiereVerification) {
                    premiereVerification = false;
                    maj.apresChargement();
                } else {
                    maj.siPretMontrer();
                }
            }
        }

        @Override
        public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError e) {
            if (r.isForMainFrame()) {
                cacherDemarrage();
                montrerErreur();
            }
        }

        @Override
        public boolean onRenderProcessGone(WebView v, android.webkit.RenderProcessGoneDetail d) {
            racine.removeView(web);
            web.destroy();
            web = null;
            ouvrir("/");
            return true;
        }
    }

    private final class Chrome extends WebChromeClient {
        @Override
        public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> rappel, FileChooserParams p) {
            if (rappelFichiers != null) rappelFichiers.onReceiveValue(null);
            rappelFichiers = rappel;
            try {
                startActivityForResult(intentionFichiers(p), REQ_FICHIERS);
                return true;
            } catch (ActivityNotFoundException e) {
                rappelFichiers = null;
                Toast.makeText(MainActivity.this, "Aucune application pour choisir un fichier.", Toast.LENGTH_SHORT).show();
                return false;
            }
        }

        @Override
        public void onPermissionRequest(PermissionRequest r) {
            boolean micro = false;
            for (String res : r.getResources()) if (PermissionRequest.RESOURCE_AUDIO_CAPTURE.equals(res)) micro = true;
            if (!micro || !memeOrigine(r.getOrigin())) {
                r.deny();
                return;
            }
            if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) {
                r.grant(new String[] {PermissionRequest.RESOURCE_AUDIO_CAPTURE});
            } else {
                if (demandeMicro != null) demandeMicro.deny();
                demandeMicro = r;
                requestPermissions(new String[] {Manifest.permission.RECORD_AUDIO}, REQ_MICRO);
            }
        }
    }

    /** Ce que la page Ragoria peut demander au téléphone : rien d'autre que ces trois gestes. */
    private final class Pont {
        @JavascriptInterface
        public void barColor(String couleur) {
            if (couleur == null || !couleur.matches("#[0-9a-fA-F]{6}")) return;
            int c = Color.parseColor(couleur);
            ui.post(() -> {
                couleurBarres = c;
                if (accueil == null && erreur == null) appliquerBarres(c);
            });
        }

        @JavascriptInterface
        public boolean share(String titre, String contenu) {
            if (contenu == null || contenu.length() > 100_000) return false;
            Intent i = new Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, contenu);
            if (titre != null) i.putExtra(Intent.EXTRA_SUBJECT, titre);
            ui.post(() -> {
                try {
                    startActivity(Intent.createChooser(i, titre == null ? "Partager" : titre));
                } catch (ActivityNotFoundException ignore) {
                    // aucune application de partage
                }
            });
            return true;
        }

        /** Cette version sait reprendre un accord donné dans le navigateur (ADR-0096). */
        @JavascriptInterface
        public boolean canLink() {
            return true;
        }

        @JavascriptInterface
        public String server() {
            return serveur == null ? "" : serveur;
        }

        /** Écoute sur le téléphone (ADR-0051) : « ok », ou « permission » si le micro est demandé. */
        @JavascriptInterface
        public String voiceStart() {
            if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
                ui.post(() -> requestPermissions(new String[] {Manifest.permission.RECORD_AUDIO}, REQ_MICRO_NATIF));
                return "permission";
            }
            voix.ecouter();
            return "ok";
        }

        @JavascriptInterface
        public void voiceFinish() {
            voix.terminer();
        }

        @JavascriptInterface
        public void voiceCancel() {
            voix.annuler();
        }

        /** Lecture à voix haute d'un texte déjà nettoyé par la page ; false si la synthèse manque. */
        @JavascriptInterface
        public boolean speak(String texte) {
            if (texte == null || texte.length() > 200_000) return false;
            return voix.lireTexte(texte);
        }

        @JavascriptInterface
        public void speakStop() {
            voix.arreterLecture();
        }

        /** Ouvre le scanner (ADR-0051) ; le PDF revient par l'événement « scan ». */
        @JavascriptInterface
        public boolean scan() {
            ui.post(() -> {
                try {
                    startActivityForResult(new Intent(MainActivity.this, ScanActivity.class), REQ_SCAN);
                } catch (ActivityNotFoundException ignore) {
                    // impossible : activité interne
                }
            });
            return true;
        }

        /** Version de l'application et mise à jour disponible (ADR-0052) : {version, code, update?}. */
        @JavascriptInterface
        public String appInfo() {
            return maj.info();
        }

        /** Ouvre l'écran « À propos » (version, mises à jour, notifications, licences). */
        @JavascriptInterface
        public void about() {
            ui.post(() -> maj.ouvrirAPropos());
        }

        /** PDF scanné à reprendre (une seule fois) : {id, name, size, pages, text} ou chaîne vide. */
        @JavascriptInterface
        public String pendingScan() {
            String s = scanEnAttente;
            scanEnAttente = null;
            return s == null ? "" : s;
        }
    }

    /** Ce que le panneau de mise à jour peut demander à l'activité. */
    private final class HoteMaj implements PanneauMaj.Hote {
        @Override
        public boolean libre() {
            return accueil == null && erreur == null && demarrage == null && web != null && pageChargee;
        }

        @Override
        public void barresArdoise(boolean ardoise) {
            appliquerBarres(ardoise || accueil != null || erreur != null ? ARDOISE : couleurBarres);
        }

        @Override
        public void changerServeur() {
            montrerAccueil(true);
        }

        @Override
        public String serveur() {
            return serveur;
        }
    }

    /** Événement vers la page : window « ragoria-android », detail = o. */
    private void emettre(JSONObject o) {
        String js = "window.dispatchEvent(new CustomEvent('ragoria-android',{detail:" + o + "}))";
        ui.post(() -> {
            if (web != null && pageChargee) web.evaluateJavascript(js, null);
        });
    }

    private void nettoyerScans() {
        File[] l = new File(getCacheDir(), "scans").listFiles();
        long limite = System.currentTimeMillis() - 24L * 3600 * 1000;
        if (l != null) for (File f : l) if (f.lastModified() < limite) //noinspection ResultOfMethodCallIgnored
            f.delete();
    }

    private void recevoirScan(int res, Intent data) {
        try {
            if (res != RESULT_OK || data == null || data.getStringExtra(ScanActivity.EXTRA_CHEMIN) == null) {
                emettre(new JSONObject().put("type", "scan").put("event", "cancel"));
                return;
            }
            File f = new File(data.getStringExtra(ScanActivity.EXTRA_CHEMIN));
            String nom = data.getStringExtra(ScanActivity.EXTRA_NOM);
            String id = partage.ajouterScan(f, nom);
            scanEnAttente = new JSONObject().put("id", id).put("name", nom).put("size", f.length())
                    .put("pages", data.getIntExtra(ScanActivity.EXTRA_PAGES, 1))
                    .put("text", data.getBooleanExtra(ScanActivity.EXTRA_TEXTE, false)).toString();
            // L'application a pu être fermée pendant le scan : on rouvre « Mes documents ».
            if (web == null || !pageChargee) ouvrir("/mes-documents");
            else emettre(new JSONObject().put("type", "scan").put("event", "done"));
        } catch (JSONException ignore) {
            // valeurs simples : n'arrive pas
        }
    }

    // ------------------------------------------------------------------ fichiers et appareil photo

    private Intent intentionFichiers(WebChromeClient.FileChooserParams p) {
        LinkedHashSet<String> types = new LinkedHashSet<>();
        for (String a : p.getAcceptTypes()) {
            for (String t : a.split(",")) {
                t = t.trim().toLowerCase(Locale.ROOT);
                if (t.isEmpty()) continue;
                if (t.startsWith(".")) {
                    String m = MimeTypeMap.getSingleton().getMimeTypeFromExtension(t.substring(1));
                    if (m != null) types.add(m);
                } else {
                    types.add(t);
                }
            }
        }
        boolean images = types.isEmpty();
        for (String t : types) if (t.startsWith("image/")) images = true;
        Intent camera = images ? intentionPhoto() : null;
        if (p.isCaptureEnabled() && camera != null) return camera; // « Prendre une photo » du scanner
        Intent choix = new Intent(Intent.ACTION_GET_CONTENT).addCategory(Intent.CATEGORY_OPENABLE);
        if (types.size() == 1) choix.setType(types.iterator().next());
        else {
            choix.setType("*/*");
            if (!types.isEmpty()) choix.putExtra(Intent.EXTRA_MIME_TYPES, types.toArray(new String[0]));
        }
        if (p.getMode() == WebChromeClient.FileChooserParams.MODE_OPEN_MULTIPLE) choix.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
        Intent chooser = Intent.createChooser(choix, "Choisir un document");
        if (camera != null) chooser.putExtra(Intent.EXTRA_INITIAL_INTENTS, new Intent[] {camera});
        return chooser;
    }

    private Intent intentionPhoto() {
        File f = new File(FichiersProvider.dossierPhotos(this), "page-" + System.currentTimeMillis() + ".jpg");
        photo = FichiersProvider.uri(f);
        Intent i = new Intent(MediaStore.ACTION_IMAGE_CAPTURE);
        i.putExtra(MediaStore.EXTRA_OUTPUT, photo);
        i.setClipData(ClipData.newRawUri("photo", photo));
        i.addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION | Intent.FLAG_GRANT_READ_URI_PERMISSION);
        return i;
    }

    /** Photos d'il y a plus d'un jour : déjà envoyées ou abandonnées. */
    private void nettoyerPhotos() {
        File[] l = FichiersProvider.dossierPhotos(this).listFiles();
        long limite = System.currentTimeMillis() - 24L * 3600 * 1000;
        if (l != null) for (File f : l) if (f.lastModified() < limite) //noinspection ResultOfMethodCallIgnored
            f.delete();
    }

    @Override
    protected void onActivityResult(int req, int res, Intent data) {
        super.onActivityResult(req, res, data);
        if (req == REQ_SCAN) {
            recevoirScan(res, data);
            return;
        }
        if (req != REQ_FICHIERS || rappelFichiers == null) return;
        Uri[] choisis = null;
        if (res == RESULT_OK) {
            List<Uri> l = new ArrayList<>();
            if (data != null && data.getClipData() != null) {
                for (int k = 0; k < data.getClipData().getItemCount(); k++) {
                    Uri u = data.getClipData().getItemAt(k).getUri();
                    if (u != null && !u.equals(photo)) l.add(u);
                }
            }
            if (l.isEmpty() && data != null && data.getData() != null) l.add(data.getData());
            if (l.isEmpty() && photo != null) {
                File f = new File(FichiersProvider.dossierPhotos(this), photo.getLastPathSegment());
                if (f.length() > 0) l.add(photo);
            }
            if (!l.isEmpty()) choisis = l.toArray(new Uri[0]);
        }
        rappelFichiers.onReceiveValue(choisis);
        rappelFichiers = null;
        photo = null;
    }

    @Override
    public void onRequestPermissionsResult(int req, String[] perms, int[] res) {
        super.onRequestPermissionsResult(req, perms, res);
        if (req == PanneauMaj.REQ_NOTIFS) {
            maj.permissionNotifications(res.length > 0 && res[0] == PackageManager.PERMISSION_GRANTED);
            return;
        }
        if (req == REQ_MICRO_NATIF) {
            if (res.length > 0 && res[0] == PackageManager.PERMISSION_GRANTED) voix.ecouter();
            else {
                try {
                    emettre(new JSONObject().put("type", "voice").put("event", "error").put("message", "L'accès au micro a été refusé."));
                } catch (JSONException ignore) {
                    // n'arrive pas
                }
            }
            return;
        }
        if (req != REQ_MICRO || demandeMicro == null) return;
        if (res.length > 0 && res[0] == PackageManager.PERMISSION_GRANTED) demandeMicro.grant(new String[] {PermissionRequest.RESOURCE_AUDIO_CAPTURE});
        else demandeMicro.deny();
        demandeMicro = null;
    }

    // ------------------------------------------------------------------ téléchargements

    /**
     * Exports demandés (« attachment ») : dossier Téléchargements/Ragoria. Documents ouverts pour être
     * lus : dossier privé de l'application, puis ouverts dans la visionneuse du téléphone.
     */
    private void telecharger(String url, String agent, String disposition, String type, long taille) {
        Uri u = Uri.parse(url);
        if (!memeOrigine(u)) {
            Toast.makeText(this, "Téléchargement refusé : il ne vient pas de votre serveur.", Toast.LENGTH_SHORT).show();
            return;
        }
        String nom = URLUtil.guessFileName(url, disposition, type);
        boolean export = disposition != null && disposition.toLowerCase(Locale.ROOT).startsWith("attachment");
        DownloadManager.Request r = new DownloadManager.Request(u);
        String cookies = CookieManager.getInstance().getCookie(url);
        if (cookies != null) r.addRequestHeader("Cookie", cookies);
        r.addRequestHeader("User-Agent", agent);
        r.setTitle(nom);
        if (type != null && !type.isEmpty()) r.setMimeType(type);
        r.setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
        if (export && Build.VERSION.SDK_INT >= 29) r.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, "Ragoria/" + nom);
        else r.setDestinationInExternalFilesDir(this, Environment.DIRECTORY_DOWNLOADS, nom);
        DownloadManager dm = (DownloadManager) getSystemService(DOWNLOAD_SERVICE);
        if (dm == null) return;
        long id = dm.enqueue(r);
        synchronized (aOuvrir) {
            aOuvrir.add(id);
        }
        Toast.makeText(this, (export ? "Téléchargement de « " : "Ouverture de « ") + nom + " »…", Toast.LENGTH_SHORT).show();
    }

    private final BroadcastReceiver finTelechargement = new BroadcastReceiver() {
        @Override
        public void onReceive(Context c, Intent i) {
            long id = i.getLongExtra(DownloadManager.EXTRA_DOWNLOAD_ID, -1);
            synchronized (aOuvrir) {
                if (!aOuvrir.remove(id)) return;
            }
            DownloadManager dm = (DownloadManager) getSystemService(DOWNLOAD_SERVICE);
            if (dm == null) return;
            int statut = DownloadManager.STATUS_FAILED;
            try (Cursor k = dm.query(new DownloadManager.Query().setFilterById(id))) {
                if (k != null && k.moveToFirst()) statut = k.getInt(k.getColumnIndexOrThrow(DownloadManager.COLUMN_STATUS));
            }
            if (statut != DownloadManager.STATUS_SUCCESSFUL) {
                Toast.makeText(c, "Le téléchargement a échoué.", Toast.LENGTH_LONG).show();
                return;
            }
            Uri fichier = dm.getUriForDownloadedFile(id);
            if (fichier == null) return;
            Intent voir = new Intent(Intent.ACTION_VIEW).setDataAndType(fichier, dm.getMimeTypeForDownloadedFile(id));
            voir.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            try {
                startActivity(voir);
            } catch (ActivityNotFoundException e) {
                Toast.makeText(c, "Fichier enregistré. Aucune application pour l'ouvrir.", Toast.LENGTH_LONG).show();
            }
        }
    };

    private void registrerTelechargements() {
        IntentFilter f = new IntentFilter(DownloadManager.ACTION_DOWNLOAD_COMPLETE);
        // Diffusion du gestionnaire de téléchargements du système (indicateur ignoré avant Android 13).
        registerReceiver(finTelechargement, f, Context.RECEIVER_EXPORTED);
    }

    // ------------------------------------------------------------------ partage reçu

    private void recevoirPartage(Intent i) {
        Toast.makeText(this, "Préparation du partage…", Toast.LENGTH_SHORT).show();
        fond.execute(() -> {
            partage.prendre(this, i);
            ui.post(() -> {
                if (isFinishing() || isDestroyed()) return;
                if (!partage.present()) {
                    Toast.makeText(this, "Rien à partager : fichier illisible ou trop volumineux (64 Mo au plus).", Toast.LENGTH_LONG).show();
                    if (serveur == null) montrerAccueil(false);
                    else if (web == null) ouvrir("/");
                    return;
                }
                if (serveur == null) montrerAccueil(false);
                else ouvrir("/partager?android=1");
            });
        });
    }
}
