// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
package com.archivexa.ragoria;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Insets;
import android.graphics.Matrix;
import android.graphics.Paint;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.media.ExifInterface;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.provider.MediaStore;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.GridLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;
import com.googlecode.leptonica.android.Pix;
import com.googlecode.leptonica.android.ReadFile;
import com.googlecode.tesseract.android.TessBaseAPI;
import com.googlecode.tesseract.android.TessPdfRenderer;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.Calendar;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Scanner intelligent (ADR-0051) : photo → feuille détectée et redressée → rendu « Document »,
 * « Couleur » ou « Noir et blanc » → texte reconnu sur le téléphone → PDF au texte sélectionnable.
 * Le PDF est rendu à MainActivity, qui le remet à « Mes documents ».
 */
public final class ScanActivity extends Activity {
    static final String EXTRA_CHEMIN = "chemin";
    static final String EXTRA_NOM = "nom";
    static final String EXTRA_PAGES = "pages";
    static final String EXTRA_TEXTE = "texte";

    private static final int REQ_PHOTO = 1;
    private static final int REQ_GALERIE = 2;
    private static final int MAX_PAGES = 40;
    private static final int MAX_SOURCE = 2600; // photo de travail
    private static final int MAX_PAGE = 2000; // page redressée : assez pour l'OCR, légère à envoyer
    private static final String TESSDATA = "tesseract-best-1";

    private static final int ARDOISE = 0xFF0F0F11;
    private static final int CARTE = 0xFF1B1B1E;
    private static final int OR = 0xFFF4F4F5;
    private static final int CRAIE = 0xFFF4F4F5;
    private static final int GRIS = 0xFF9C9DA5;
    private static final int TRAIT = 0xFF3A3A40;

    private static final String[] RENDUS = {"Document", "Couleur", "Noir et blanc"};
    private static final String[] LANGUES = {"Français", "Anglais", "Les deux"};
    private static final String[] CODES_LANGUES = {"fra", "eng", "fra+eng"};

    /** Une page : photo de travail, coins (pixels de cette photo), page redressée. */
    private static final class Page {
        File source;
        float[] coins;
        File redressee;
        Bitmap vignette;
    }

    private final ExecutorService fil = Executors.newSingleThreadExecutor();
    private final Handler ui = new Handler(Looper.getMainLooper());
    private final List<Page> pages = new ArrayList<>();
    private FrameLayout racine;
    private File photo;
    private int rendu = 0;
    private int langue = 0;
    private volatile boolean annule;
    private volatile TessBaseAPI ocrEnCours;

    // Recadrage en cours : page nouvelle (index -1) ou reprise d'une page existante.
    private Page recadree;
    private int indexRecadre = -1;
    private Bitmap apercu;
    private float facteurApercu = 1;
    private float[] coinsDetectes;

    // ------------------------------------------------------------------ cycle de vie

    @Override
    protected void onCreate(Bundle etat) {
        super.onCreate(etat);
        racine = new FrameLayout(this);
        racine.setBackgroundColor(ARDOISE);
        setContentView(racine);
        getWindow().setStatusBarColor(ARDOISE);
        getWindow().setNavigationBarColor(ARDOISE);
        if (Build.VERSION.SDK_INT >= 30) {
            getWindow().setDecorFitsSystemWindows(false);
            racine.setOnApplyWindowInsetsListener((v, insets) -> {
                Insets b = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
                v.setPadding(b.left, b.top, b.right, b.bottom);
                return WindowInsets.CONSUMED;
            });
        }
        if (etat != null) restaurer(etat);
        else nettoyer();
        if (etat == null) prendrePhoto();
        else montrerPages();
    }

    /** Le téléphone peut fermer l'application pendant la prise de vue : on garde de quoi reprendre. */
    @Override
    protected void onSaveInstanceState(Bundle b) {
        super.onSaveInstanceState(b);
        if (photo != null) b.putString("photo", photo.getAbsolutePath());
        b.putInt("rendu", rendu);
        b.putInt("langue", langue);
        ArrayList<String> sources = new ArrayList<>(), redressees = new ArrayList<>();
        float[] tous = new float[pages.size() * 8];
        for (int i = 0; i < pages.size(); i++) {
            sources.add(pages.get(i).source.getAbsolutePath());
            redressees.add(pages.get(i).redressee.getAbsolutePath());
            System.arraycopy(pages.get(i).coins, 0, tous, i * 8, 8);
        }
        b.putStringArrayList("sources", sources);
        b.putStringArrayList("redressees", redressees);
        b.putFloatArray("coins", tous);
    }

    private void restaurer(Bundle b) {
        String p = b.getString("photo");
        if (p != null) photo = new File(p);
        rendu = b.getInt("rendu");
        langue = b.getInt("langue");
        ArrayList<String> sources = b.getStringArrayList("sources"), redressees = b.getStringArrayList("redressees");
        float[] tous = b.getFloatArray("coins");
        if (sources == null || redressees == null || tous == null) return;
        for (int i = 0; i < sources.size(); i++) {
            Page pg = new Page();
            pg.source = new File(sources.get(i));
            pg.redressee = new File(redressees.get(i));
            pg.coins = new float[8];
            System.arraycopy(tous, i * 8, pg.coins, 0, 8);
            if (pg.source.isFile() && pg.redressee.isFile()) pages.add(pg);
        }
        fil.execute(this::vignettes);
    }

    @Override
    protected void onDestroy() {
        annule = true;
        TessBaseAPI t = ocrEnCours;
        if (t != null) t.stop();
        fil.shutdown();
        super.onDestroy();
    }

    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {
        if (recadree != null && !pages.isEmpty()) {
            recadree = null;
            montrerPages();
            return;
        }
        if (pages.isEmpty()) {
            abandonner();
            return;
        }
        new AlertDialog.Builder(this, android.R.style.Theme_DeviceDefault_Dialog_Alert)
                .setTitle("Abandonner le scan ?")
                .setMessage(pages.size() + (pages.size() > 1 ? " pages seront perdues." : " page sera perdue."))
                .setNegativeButton("Continuer", null)
                .setPositiveButton("Abandonner", (d, w) -> abandonner())
                .show();
    }

    private void abandonner() {
        nettoyer();
        setResult(RESULT_CANCELED);
        finish();
    }

    private File dossier() {
        File d = new File(getCacheDir(), "scan");
        //noinspection ResultOfMethodCallIgnored
        d.mkdirs();
        return d;
    }

    /** Fichiers de travail d'un scan précédent (les PDF remis à la page sont dans cache/scans). */
    private void nettoyer() {
        Voix.effacer(dossier());
    }

    // ------------------------------------------------------------------ éléments d'interface

    private int dp(float v) {
        return Math.round(TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v, getResources().getDisplayMetrics()));
    }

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
        t.setLineSpacing(0, 1.2f);
        if (gras) t.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        return t;
    }

    private Button bouton(String s, boolean principal) {
        Button b = new Button(this);
        b.setText(s);
        b.setAllCaps(false);
        b.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        b.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        b.setTextColor(principal ? ARDOISE : CRAIE);
        b.setBackground(principal ? fond(OR, 0, 14) : fond(Color.TRANSPARENT, TRAIT, 14));
        b.setStateListAnimator(null);
        b.setMinHeight(dp(50));
        b.setPadding(dp(12), 0, dp(12), 0);
        return b;
    }

    private LinearLayout.LayoutParams poids() {
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1);
        p.setMarginStart(dp(5));
        p.setMarginEnd(dp(5));
        return p;
    }

    /** Rangée de choix exclusifs (rendu, langue) ; le choix actif est doré. */
    private LinearLayout choix(String titre, String[] options, int actuel, java.util.function.IntConsumer quand) {
        LinearLayout bloc = new LinearLayout(this);
        bloc.setOrientation(LinearLayout.VERTICAL);
        TextView t = texte(titre, 13, GRIS, false);
        t.setPadding(dp(4), 0, 0, dp(6));
        bloc.addView(t);
        LinearLayout rangee = new LinearLayout(this);
        List<TextView> puces = new ArrayList<>();
        for (int i = 0; i < options.length; i++) {
            TextView p = texte(options[i], 14, CRAIE, true);
            p.setGravity(Gravity.CENTER);
            p.setMinHeight(dp(40));
            p.setPadding(dp(8), 0, dp(8), 0);
            final int k = i;
            p.setOnClickListener(v -> {
                for (int j = 0; j < puces.size(); j++) styler(puces.get(j), j == k);
                quand.accept(k);
            });
            styler(p, i == actuel);
            puces.add(p);
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1);
            if (i > 0) lp.setMarginStart(dp(6));
            rangee.addView(p, lp);
        }
        bloc.addView(rangee);
        return bloc;
    }

    private void styler(TextView p, boolean actif) {
        p.setBackground(actif ? fond(0x33F4F4F5, OR, 12) : fond(CARTE, TRAIT, 12));
        p.setTextColor(actif ? OR : CRAIE);
        p.setSelected(actif);
    }

    private void remplacer(View v) {
        racine.removeAllViews();
        racine.addView(v, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        v.setAlpha(0);
        v.animate().alpha(1).setDuration(180).start();
    }

    private View attente(String message) {
        LinearLayout l = new LinearLayout(this);
        l.setOrientation(LinearLayout.VERTICAL);
        l.setGravity(Gravity.CENTER);
        ProgressBar p = new ProgressBar(this);
        p.setIndeterminateTintList(android.content.res.ColorStateList.valueOf(OR));
        l.addView(p);
        TextView t = texte(message, 15, CRAIE, false);
        t.setPadding(0, dp(16), 0, 0);
        l.addView(t);
        return l;
    }

    // ------------------------------------------------------------------ prise de vue

    private void prendrePhoto() {
        if (pages.size() >= MAX_PAGES) {
            Toast.makeText(this, MAX_PAGES + " pages au plus par scan.", Toast.LENGTH_SHORT).show();
            return;
        }
        photo = new File(FichiersProvider.dossierPhotos(this), "scan-" + System.currentTimeMillis() + ".jpg");
        Uri u = FichiersProvider.uri(photo);
        Intent i = new Intent(MediaStore.ACTION_IMAGE_CAPTURE);
        i.putExtra(MediaStore.EXTRA_OUTPUT, u);
        i.setClipData(ClipData.newRawUri("photo", u));
        i.addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION | Intent.FLAG_GRANT_READ_URI_PERMISSION);
        try {
            startActivityForResult(i, REQ_PHOTO);
        } catch (ActivityNotFoundException e) {
            Toast.makeText(this, "Aucune application Appareil photo : choisissez une image.", Toast.LENGTH_SHORT).show();
            choisirImages();
        }
    }

    private void choisirImages() {
        Intent i = new Intent(Intent.ACTION_GET_CONTENT).addCategory(Intent.CATEGORY_OPENABLE).setType("image/*");
        i.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
        try {
            startActivityForResult(Intent.createChooser(i, "Choisir des pages"), REQ_GALERIE);
        } catch (ActivityNotFoundException e) {
            Toast.makeText(this, "Aucune application pour choisir une image.", Toast.LENGTH_SHORT).show();
            if (pages.isEmpty()) abandonner();
        }
    }

    @Override
    protected void onActivityResult(int req, int res, Intent data) {
        super.onActivityResult(req, res, data);
        if (req == REQ_PHOTO) {
            File f = photo;
            photo = null;
            if (res == RESULT_OK && f != null && f.length() > 0) {
                remplacer(attente("Recherche des bords de la feuille…"));
                fil.execute(() -> {
                    Page p = charger(Uri.fromFile(f), f);
                    //noinspection ResultOfMethodCallIgnored
                    f.delete();
                    ui.post(() -> {
                        if (p == null) erreurImage();
                        else recadrer(p, -1);
                    });
                });
            } else if (pages.isEmpty()) {
                abandonner();
            } else {
                montrerPages();
            }
            return;
        }
        if (req == REQ_GALERIE) {
            List<Uri> uris = new ArrayList<>();
            if (res == RESULT_OK && data != null) {
                if (data.getClipData() != null) {
                    for (int k = 0; k < data.getClipData().getItemCount(); k++) uris.add(data.getClipData().getItemAt(k).getUri());
                } else if (data.getData() != null) {
                    uris.add(data.getData());
                }
            }
            if (uris.isEmpty()) {
                if (pages.isEmpty()) abandonner();
                else montrerPages();
                return;
            }
            int place = MAX_PAGES - pages.size();
            if (uris.size() > place) {
                Toast.makeText(this, MAX_PAGES + " pages au plus : " + place + " ajoutée(s).", Toast.LENGTH_LONG).show();
                uris = uris.subList(0, Math.max(0, place));
            }
            List<Uri> liste = new ArrayList<>(uris);
            if (liste.size() == 1) {
                remplacer(attente("Recherche des bords de la feuille…"));
                fil.execute(() -> {
                    Page p = charger(liste.get(0), null);
                    ui.post(() -> {
                        if (p == null) erreurImage();
                        else recadrer(p, -1);
                    });
                });
                return;
            }
            // Plusieurs images : bords détectés et pages ajoutées d'office ; un toucher pour corriger.
            remplacer(attente("Préparation de " + liste.size() + " pages…"));
            fil.execute(() -> {
                int lues = 0;
                for (Uri u : liste) {
                    if (annule) return;
                    Page p = charger(u, null);
                    if (p == null) continue;
                    try {
                        redresser(p);
                        p.vignette = vignette(p.redressee);
                        lues++;
                        ui.post(() -> pages.add(p));
                    } catch (IOException | OutOfMemoryError ignore) {
                        // image ignorée
                    }
                }
                int n = lues;
                ui.post(() -> {
                    if (n < liste.size()) Toast.makeText(this, (liste.size() - n) + " image(s) illisible(s) ignorée(s).", Toast.LENGTH_LONG).show();
                    if (pages.isEmpty()) abandonner();
                    else montrerPages();
                });
            });
        }
    }

    private void erreurImage() {
        Toast.makeText(this, "Image illisible.", Toast.LENGTH_LONG).show();
        if (pages.isEmpty()) abandonner();
        else montrerPages();
    }

    /** Photo → copie de travail (orientation corrigée, 2600 px au plus) et coins détectés. */
    private Page charger(Uri u, File fichier) {
        try {
            BitmapFactory.Options o = new BitmapFactory.Options();
            o.inJustDecodeBounds = true;
            try (InputStream in = ouvrir(u, fichier)) {
                BitmapFactory.decodeStream(in, null, o);
            }
            if (o.outWidth <= 0 || o.outHeight <= 0) return null;
            int echant = 1;
            while (Math.max(o.outWidth, o.outHeight) / (echant * 2) >= MAX_SOURCE) echant *= 2;
            BitmapFactory.Options d = new BitmapFactory.Options();
            d.inSampleSize = echant;
            Bitmap b;
            try (InputStream in = ouvrir(u, fichier)) {
                b = BitmapFactory.decodeStream(in, null, d);
            }
            if (b == null) return null;
            int rotation = 0;
            try (InputStream in = ouvrir(u, fichier)) {
                int or = new ExifInterface(in).getAttributeInt(ExifInterface.TAG_ORIENTATION, ExifInterface.ORIENTATION_NORMAL);
                rotation = or == ExifInterface.ORIENTATION_ROTATE_90 ? 90 : or == ExifInterface.ORIENTATION_ROTATE_180 ? 180 : or == ExifInterface.ORIENTATION_ROTATE_270 ? 270 : 0;
            } catch (IOException ignore) {
                // pas d'EXIF : image prise telle quelle
            }
            float k = Math.min(1f, (float) MAX_SOURCE / Math.max(b.getWidth(), b.getHeight()));
            if (rotation != 0 || k < 1f) {
                Matrix m = new Matrix();
                m.postScale(k, k);
                m.postRotate(rotation);
                Bitmap r = Bitmap.createBitmap(b, 0, 0, b.getWidth(), b.getHeight(), m, true);
                if (r != b) b.recycle();
                b = r;
            }
            Page p = new Page();
            p.source = new File(dossier(), "source-" + System.nanoTime() + ".jpg");
            ecrireJpeg(b, p.source, 92);
            p.coins = detecter(b);
            b.recycle();
            return p;
        } catch (IOException | OutOfMemoryError | SecurityException e) {
            return null;
        }
    }

    private InputStream ouvrir(Uri u, File fichier) throws IOException {
        if (fichier != null) return Files.newInputStream(fichier.toPath());
        InputStream in = getContentResolver().openInputStream(u);
        if (in == null) throw new IOException("illisible");
        return in;
    }

    /** Coins de la feuille sur une version réduite (400 px) ; toute la photo si rien de net. */
    private static float[] detecter(Bitmap b) {
        float k = Math.min(1f, 400f / Math.max(b.getWidth(), b.getHeight()));
        int w = Math.max(16, Math.round(b.getWidth() * k)), h = Math.max(16, Math.round(b.getHeight() * k));
        Bitmap petit = Bitmap.createScaledBitmap(b, w, h, true);
        int[] px = new int[w * h];
        petit.getPixels(px, 0, w, 0, 0, w, h);
        if (petit != b) petit.recycle();
        float[] c = Feuille.detecter(px, w, h);
        if (c == null) return toutePhoto(b.getWidth(), b.getHeight());
        float sx = (float) b.getWidth() / w, sy = (float) b.getHeight() / h;
        for (int i = 0; i < 8; i += 2) {
            c[i] *= sx;
            c[i + 1] *= sy;
        }
        return c;
    }

    private static float[] toutePhoto(int w, int h) {
        return new float[] {0, 0, w, 0, w, h, 0, h};
    }

    private static void ecrireJpeg(Bitmap b, File f, int qualite) throws IOException {
        try (OutputStream out = new FileOutputStream(f)) {
            if (!b.compress(Bitmap.CompressFormat.JPEG, qualite, out)) throw new IOException("compression");
        }
    }

    // ------------------------------------------------------------------ recadrage

    private void recadrer(Page p, int index) {
        recadree = p;
        indexRecadre = index;
        BitmapFactory.Options o = new BitmapFactory.Options();
        o.inJustDecodeBounds = true;
        BitmapFactory.decodeFile(p.source.getAbsolutePath(), o);
        BitmapFactory.Options d = new BitmapFactory.Options();
        d.inSampleSize = Math.max(o.outWidth, o.outHeight) > 1800 ? 2 : 1;
        if (apercu != null) apercu.recycle();
        apercu = BitmapFactory.decodeFile(p.source.getAbsolutePath(), d);
        if (apercu == null) {
            erreurImage();
            return;
        }
        facteurApercu = (float) apercu.getWidth() / o.outWidth;
        float[] c = new float[8];
        for (int i = 0; i < 8; i++) c[i] = p.coins[i] * facteurApercu;
        coinsDetectes = c.clone();

        LinearLayout l = new LinearLayout(this);
        l.setOrientation(LinearLayout.VERTICAL);
        TextView titre = texte("Ajustez les coins", 20, CRAIE, true);
        titre.setPadding(dp(20), dp(14), dp(20), 0);
        l.addView(titre);
        TextView aide = texte("Faites glisser chaque coin sur un angle de la feuille.", 14, GRIS, false);
        aide.setPadding(dp(20), dp(2), dp(20), 0);
        l.addView(aide);

        CoinsVue vue = new CoinsVue(this);
        l.addView(vue, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1));

        LinearLayout outils = new LinearLayout(this);
        outils.setPadding(dp(15), 0, dp(15), dp(8));
        Button pivoter = bouton("↻ Pivoter", false);
        Button tout = bouton("Toute la photo", false);
        outils.addView(pivoter, poids());
        outils.addView(tout, poids());
        l.addView(outils);

        LinearLayout bas = new LinearLayout(this);
        bas.setPadding(dp(15), 0, dp(15), dp(14));
        Button reprendre = bouton(index >= 0 ? "Annuler" : "Reprendre", false);
        Button valider = bouton("Valider", true);
        bas.addView(reprendre, poids());
        bas.addView(valider, poids());
        l.addView(bas);

        vue.definir(apercu, c, valide -> {
            valider.setEnabled(valide);
            valider.setAlpha(valide ? 1f : 0.45f);
        });
        tout.setOnClickListener(v -> {
            float[] plein = toutePhoto(apercu.getWidth(), apercu.getHeight());
            boolean dejaPlein = java.util.Arrays.equals(vue.coins(), plein);
            vue.coins(dejaPlein ? coinsDetectes : plein);
            tout.setText(dejaPlein ? "Toute la photo" : "Feuille détectée");
        });
        pivoter.setOnClickListener(v -> pivoter(p, vue));
        reprendre.setOnClickListener(v -> {
            recadree = null;
            if (index >= 0) montrerPages();
            else {
                //noinspection ResultOfMethodCallIgnored
                p.source.delete();
                prendrePhoto();
            }
        });
        valider.setOnClickListener(v -> {
            float[] k = vue.coins();
            for (int i = 0; i < 8; i++) p.coins[i] = k[i] / facteurApercu;
            valider.setEnabled(false);
            remplacer(attente("Redressement de la page…"));
            fil.execute(() -> {
                try {
                    redresser(p);
                    p.vignette = vignette(p.redressee);
                    ui.post(() -> {
                        if (index >= 0 && index < pages.size()) pages.set(index, p);
                        else pages.add(p);
                        recadree = null;
                        montrerPages();
                    });
                } catch (IOException | OutOfMemoryError e) {
                    ui.post(this::erreurImage);
                }
            });
        });
        remplacer(l);
    }

    /** Quart de tour de la photo de travail ; les coins suivent. */
    private void pivoter(Page p, CoinsVue vue) {
        float[] k = vue.coins();
        for (int i = 0; i < 8; i++) p.coins[i] = k[i] / facteurApercu;
        remplacer(attente("Rotation…"));
        fil.execute(() -> {
            try {
                Bitmap b = BitmapFactory.decodeFile(p.source.getAbsolutePath());
                if (b == null) throw new IOException("illisible");
                int h = b.getHeight();
                Matrix m = new Matrix();
                m.postRotate(90);
                Bitmap r = Bitmap.createBitmap(b, 0, 0, b.getWidth(), b.getHeight(), m, true);
                b.recycle();
                ecrireJpeg(r, p.source, 92);
                r.recycle();
                // (x, y) → (h − y, x), puis on remet les coins dans l'ordre haut-gauche…bas-gauche.
                float[] t = new float[8];
                for (int i = 0; i < 4; i++) {
                    t[2 * i] = h - p.coins[2 * i + 1];
                    t[2 * i + 1] = p.coins[2 * i];
                }
                p.coins = new float[] {t[6], t[7], t[0], t[1], t[2], t[3], t[4], t[5]};
                ui.post(() -> recadrer(p, indexRecadre));
            } catch (IOException | OutOfMemoryError e) {
                ui.post(this::erreurImage);
            }
        });
    }

    /** Perspective corrigée : le quadrilatère devient un rectangle (Matrix.setPolyToPoly). */
    private void redresser(Page p) throws IOException {
        Bitmap src = BitmapFactory.decodeFile(p.source.getAbsolutePath());
        if (src == null) throw new IOException("illisible");
        int[] t = Feuille.taille(p.coins, MAX_PAGE);
        Bitmap out = Bitmap.createBitmap(t[0], t[1], Bitmap.Config.ARGB_8888);
        Canvas c = new Canvas(out);
        c.drawColor(Color.WHITE);
        Matrix m = new Matrix();
        m.setPolyToPoly(p.coins, 0, new float[] {0, 0, t[0], 0, t[0], t[1], 0, t[1]}, 0, 4);
        c.drawBitmap(src, m, new Paint(Paint.FILTER_BITMAP_FLAG | Paint.ANTI_ALIAS_FLAG | Paint.DITHER_FLAG));
        src.recycle();
        if (p.redressee == null) p.redressee = new File(dossier(), "page-" + System.nanoTime() + ".jpg");
        ecrireJpeg(out, p.redressee, 92);
        out.recycle();
    }

    /** Vignette (300 px) avec le rendu choisi. */
    private Bitmap vignette(File f) {
        BitmapFactory.Options o = new BitmapFactory.Options();
        o.inJustDecodeBounds = true;
        BitmapFactory.decodeFile(f.getAbsolutePath(), o);
        BitmapFactory.Options d = new BitmapFactory.Options();
        d.inSampleSize = Math.max(1, Math.max(o.outWidth, o.outHeight) / 600);
        Bitmap b = BitmapFactory.decodeFile(f.getAbsolutePath(), d);
        if (b == null) return null;
        float k = Math.min(1f, 300f / Math.max(b.getWidth(), b.getHeight()));
        Bitmap v = Bitmap.createScaledBitmap(b, Math.max(1, Math.round(b.getWidth() * k)), Math.max(1, Math.round(b.getHeight() * k)), true);
        if (v != b) b.recycle();
        return appliquerRendu(v, rendu);
    }

    private void vignettes() {
        List<Page> liste = new ArrayList<>(pages);
        List<Bitmap> nouvelles = new ArrayList<>();
        for (Page p : liste) nouvelles.add(vignette(p.redressee));
        ui.post(() -> {
            for (int i = 0; i < liste.size(); i++) {
                Page p = liste.get(i);
                if (p.vignette != null && p.vignette != nouvelles.get(i)) p.vignette.recycle();
                p.vignette = nouvelles.get(i);
            }
            if (recadree == null && !isFinishing()) montrerPages();
        });
    }

    /** Applique le rendu (en place si possible) ; l'image doit être modifiable ou est copiée. */
    private static Bitmap appliquerRendu(Bitmap b, int rendu) {
        if (rendu == 1) return b;
        Bitmap m = b.isMutable() && b.getConfig() == Bitmap.Config.ARGB_8888 ? b : b.copy(Bitmap.Config.ARGB_8888, true);
        if (m != b) b.recycle();
        int w = m.getWidth(), h = m.getHeight();
        int[] px = new int[w * h];
        m.getPixels(px, 0, w, 0, 0, w, h);
        if (rendu == 0) Feuille.document(px, w, h);
        else Feuille.noirBlanc(px, w, h);
        m.setPixels(px, 0, w, 0, 0, w, h);
        return m;
    }

    // ------------------------------------------------------------------ pages

    private void montrerPages() {
        if (pages.isEmpty()) {
            prendrePhoto();
            return;
        }
        LinearLayout l = new LinearLayout(this);
        l.setOrientation(LinearLayout.VERTICAL);

        LinearLayout tete = new LinearLayout(this);
        tete.setGravity(Gravity.CENTER_VERTICAL);
        tete.setPadding(dp(20), dp(14), dp(20), dp(4));
        TextView titre = texte("Scanner", 22, CRAIE, true);
        tete.addView(titre, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        tete.addView(texte(pages.size() + (pages.size() > 1 ? " pages" : " page"), 14, GRIS, false));
        l.addView(tete);

        ScrollView defil = new ScrollView(this);
        LinearLayout corps = new LinearLayout(this);
        corps.setOrientation(LinearLayout.VERTICAL);
        corps.setPadding(dp(16), dp(8), dp(16), dp(16));
        corps.addView(choix("Rendu", RENDUS, rendu, k -> {
            rendu = k;
            fil.execute(this::vignettes);
        }));
        View espace = new View(this);
        corps.addView(espace, new LinearLayout.LayoutParams(1, dp(14)));
        corps.addView(choix("Langue du texte", LANGUES, langue, k -> langue = k));

        GridLayout grille = new GridLayout(this);
        int colonnes = getResources().getConfiguration().screenWidthDp >= 600 ? 4 : 2;
        grille.setColumnCount(colonnes);
        grille.setPadding(0, dp(16), 0, 0);
        int largeur = (getResources().getDisplayMetrics().widthPixels - dp(32) - dp(12) * colonnes) / colonnes;
        for (int i = 0; i < pages.size(); i++) grille.addView(carte(i, largeur));
        corps.addView(grille);
        defil.addView(corps);
        l.addView(defil, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1));

        LinearLayout bas = new LinearLayout(this);
        bas.setPadding(dp(15), dp(8), dp(15), dp(14));
        Button plus = bouton("+ Photo", false);
        Button galerie = bouton("Galerie", false);
        Button fin = bouton("Terminer", true);
        plus.setOnClickListener(v -> prendrePhoto());
        galerie.setOnClickListener(v -> choisirImages());
        fin.setOnClickListener(v -> terminer());
        bas.addView(plus, poids());
        bas.addView(galerie, poids());
        bas.addView(fin, poids());
        l.addView(bas);
        remplacer(l);
    }

    private View carte(int i, int largeur) {
        Page p = pages.get(i);
        FrameLayout c = new FrameLayout(this);
        c.setBackground(fond(CARTE, TRAIT, 12));
        c.setPadding(dp(6), dp(6), dp(6), dp(6));
        ImageView img = new ImageView(this);
        img.setScaleType(ImageView.ScaleType.FIT_CENTER);
        if (p.vignette != null) img.setImageBitmap(p.vignette);
        img.setContentDescription("Page " + (i + 1) + " : toucher pour recadrer");
        c.addView(img, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, Math.round(largeur * 1.3f)));
        TextView numero = texte(String.valueOf(i + 1), 13, ARDOISE, true);
        numero.setGravity(Gravity.CENTER);
        numero.setBackground(fond(OR, 0, 11));
        FrameLayout.LayoutParams np = new FrameLayout.LayoutParams(dp(22), dp(22), Gravity.BOTTOM | Gravity.START);
        np.setMargins(dp(4), 0, 0, dp(4));
        c.addView(numero, np);
        TextView suppr = texte("✕", 15, CRAIE, true);
        suppr.setGravity(Gravity.CENTER);
        suppr.setBackground(fond(0xCC000000, 0, 16));
        suppr.setContentDescription("Supprimer la page " + (i + 1));
        FrameLayout.LayoutParams sp = new FrameLayout.LayoutParams(dp(32), dp(32), Gravity.TOP | Gravity.END);
        sp.setMargins(0, dp(4), dp(4), 0);
        c.addView(suppr, sp);
        suppr.setOnClickListener(v -> {
            Page retiree = pages.remove(i);
            if (retiree.vignette != null) retiree.vignette.recycle();
            //noinspection ResultOfMethodCallIgnored
            retiree.source.delete();
            //noinspection ResultOfMethodCallIgnored
            retiree.redressee.delete();
            montrerPages();
        });
        img.setOnClickListener(v -> recadrer(p, i));
        GridLayout.LayoutParams gp = new GridLayout.LayoutParams();
        gp.width = largeur;
        gp.setMargins(dp(6), dp(6), dp(6), dp(6));
        c.setLayoutParams(gp);
        return c;
    }

    // ------------------------------------------------------------------ OCR et PDF

    private static String nomScan() {
        Calendar d = Calendar.getInstance();
        return String.format(Locale.ROOT, "Scan %04d-%02d-%02d %02dh%02d.pdf", d.get(Calendar.YEAR), d.get(Calendar.MONTH) + 1,
                d.get(Calendar.DAY_OF_MONTH), d.get(Calendar.HOUR_OF_DAY), d.get(Calendar.MINUTE));
    }

    private TextView suivi;
    private ProgressBar barre;

    private void terminer() {
        annule = false;
        LinearLayout l = new LinearLayout(this);
        l.setOrientation(LinearLayout.VERTICAL);
        l.setGravity(Gravity.CENTER);
        l.setPadding(dp(32), 0, dp(32), 0);
        TextView titre = texte("Reconnaissance du texte", 20, CRAIE, true);
        titre.setGravity(Gravity.CENTER);
        l.addView(titre);
        suivi = texte("Préparation…", 15, GRIS, false);
        suivi.setGravity(Gravity.CENTER);
        suivi.setPadding(0, dp(8), 0, dp(20));
        l.addView(suivi);
        barre = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        barre.setMax(pages.size() * 100);
        barre.setProgressTintList(android.content.res.ColorStateList.valueOf(OR));
        l.addView(barre, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(8)));
        TextView note = texte("Le texte est lu sur votre téléphone : rien n'est envoyé avant la fin.", 13, GRIS, false);
        note.setGravity(Gravity.CENTER);
        note.setPadding(0, dp(18), 0, dp(24));
        l.addView(note);
        Button arret = bouton("Annuler", false);
        arret.setOnClickListener(v -> {
            annule = true;
            TessBaseAPI t = ocrEnCours;
            if (t != null) t.stop();
            montrerPages();
        });
        l.addView(arret, new LinearLayout.LayoutParams(dp(200), ViewGroup.LayoutParams.WRAP_CONTENT));
        remplacer(l);

        List<Page> liste = new ArrayList<>(pages);
        int r = rendu;
        String code = CODES_LANGUES[langue];
        fil.execute(() -> produire(liste, r, code));
    }

    private void avancer(String message, int valeur) {
        ui.post(() -> {
            if (suivi != null) suivi.setText(message);
            if (barre != null) barre.setProgress(valeur);
        });
    }

    /** Pages au rendu choisi → OCR → PDF au texte sélectionnable ; PDF d'images si l'OCR échoue. */
    private void produire(List<Page> liste, int r, String code) {
        File sortie = new File(getCacheDir(), "scans");
        //noinspection ResultOfMethodCallIgnored
        sortie.mkdirs();
        String nom = nomScan();
        File pdf = new File(sortie, "scan-" + System.currentTimeMillis() + ".pdf");
        List<PdfImages.Image> images = new ArrayList<>();
        try {
            for (int i = 0; i < liste.size(); i++) {
                if (annule) return;
                avancer("Préparation de la page " + (i + 1) + " sur " + liste.size(), i * 100 + 10);
                Bitmap b = BitmapFactory.decodeFile(liste.get(i).redressee.getAbsolutePath(), mutable());
                if (b == null) throw new IOException("page illisible");
                b = appliquerRendu(b, r);
                File jpeg = new File(dossier(), "finale-" + i + ".jpg");
                java.io.ByteArrayOutputStream tampon = new java.io.ByteArrayOutputStream();
                b.compress(Bitmap.CompressFormat.JPEG, r == 2 ? 75 : 82, tampon);
                byte[] octets = tampon.toByteArray();
                PdfImages.resolution(octets, PdfImages.dpiA4(b.getWidth()));
                Files.write(jpeg.toPath(), octets);
                images.add(new PdfImages.Image(jpeg, b.getWidth(), b.getHeight()));
                b.recycle();
            }
        } catch (IOException | OutOfMemoryError e) {
            ui.post(() -> {
                Toast.makeText(this, "Préparation des pages impossible : mémoire insuffisante.", Toast.LENGTH_LONG).show();
                montrerPages();
            });
            return;
        }
        boolean texte = false;
        try {
            texte = ocr(images, code, pdf);
        } catch (Throwable t) { // bibliothèque native absente pour ce processeur, mémoire…
            texte = false;
        }
        if (annule) return;
        if (!texte) {
            try {
                avancer("Assemblage du PDF…", liste.size() * 100);
                PdfImages.ecrire(images, pdf);
            } catch (IOException e) {
                ui.post(() -> {
                    Toast.makeText(this, "Le PDF n'a pas pu être créé.", Toast.LENGTH_LONG).show();
                    montrerPages();
                });
                return;
            }
        }
        boolean avecTexte = texte;
        ui.post(() -> {
            Intent data = new Intent().putExtra(EXTRA_CHEMIN, pdf.getAbsolutePath()).putExtra(EXTRA_NOM, nom)
                    .putExtra(EXTRA_PAGES, liste.size()).putExtra(EXTRA_TEXTE, avecTexte);
            setResult(RESULT_OK, data);
            nettoyer();
            finish();
        });
    }

    private static BitmapFactory.Options mutable() {
        BitmapFactory.Options o = new BitmapFactory.Options();
        o.inMutable = true;
        return o;
    }

    /** Tesseract : chaque page est lue puis ajoutée au PDF, image JPEG intégrée telle quelle. */
    private boolean ocr(List<PdfImages.Image> images, String code, File pdf) throws IOException {
        File donnees = new File(getFilesDir(), TESSDATA);
        File tessdata = new File(donnees, "tessdata");
        if (!new File(donnees, ".complet").isFile()) {
            avancer("Préparation de la lecture du texte (une seule fois)…", 0);
            File[] anciens = getFilesDir().listFiles((d, n) -> n.startsWith("tesseract-"));
            if (anciens != null) for (File f : anciens) Voix.effacer(f);
            //noinspection ResultOfMethodCallIgnored
            tessdata.mkdirs();
            for (String f : new String[] {"fra.traineddata", "eng.traineddata", "pdf.ttf"}) {
                try (InputStream in = getAssets().open("tessdata/" + f); OutputStream out = new FileOutputStream(new File(tessdata, f))) {
                    byte[] b = new byte[256 * 1024];
                    int n;
                    while ((n = in.read(b)) > 0) out.write(b, 0, n);
                }
            }
            if (!new File(donnees, ".complet").createNewFile()) throw new IOException("tessdata");
        }
        TessBaseAPI api = new TessBaseAPI();
        ocrEnCours = api;
        String base = pdf.getAbsolutePath().replaceAll("\\.pdf$", "");
        TessPdfRenderer rendu = null;
        try {
            if (!api.init(donnees.getAbsolutePath(), code, TessBaseAPI.OEM_LSTM_ONLY)) return false;
            api.setPageSegMode(TessBaseAPI.PageSegMode.PSM_AUTO);
            api.setVariable("preserve_interword_spaces", "1");
            rendu = new TessPdfRenderer(api, base);
            if (!api.beginDocument(rendu, "Scan Ragoria")) return false;
            for (int i = 0; i < images.size(); i++) {
                if (annule) return false;
                PdfImages.Image im = images.get(i);
                avancer("Lecture du texte, page " + (i + 1) + " sur " + images.size(), i * 100 + 40);
                api.setVariable("user_defined_dpi", String.valueOf(PdfImages.dpiA4(im.largeur)));
                Pix pix = ReadFile.readFile(im.jpeg);
                if (pix == null) return false;
                boolean ok = api.addPageToDocument(pix, im.jpeg.getAbsolutePath(), rendu);
                pix.recycle();
                if (!ok) return false;
            }
            return api.endDocument(rendu) && pdf.length() > 0;
        } finally {
            if (rendu != null) rendu.recycle();
            api.recycle();
            ocrEnCours = null;
        }
    }
}
