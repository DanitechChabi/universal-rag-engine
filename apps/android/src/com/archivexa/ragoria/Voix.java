// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
package com.archivexa.ragoria;

import android.content.Context;
import android.content.res.AssetManager;
import android.media.AudioFormat;
import android.media.AudioRecord;
import android.media.MediaRecorder;
import android.os.Bundle;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import org.json.JSONException;
import org.json.JSONObject;
import org.vosk.LibVosk;
import org.vosk.LogLevel;
import org.vosk.Model;
import org.vosk.Recognizer;

/**
 * Conversation vocale sur le téléphone (ADR-0051) :
 * - écoute : micro (AudioRecord, 16 kHz) → Vosk, modèle français embarqué ; texte partiel pendant
 *   qu'on parle, fin de phrase au silence ; le son n'est ni conservé ni envoyé ;
 * - lecture : synthèse vocale d'Android, en français.
 * Les événements partent vers la page en JSON (voir MainActivity.emettre).
 */
final class Voix {
    interface Sortie {
        void evenement(JSONObject o);
    }

    /** Dossier du modèle, versionné : un nouveau modèle se copie à côté et l'ancien est effacé. */
    static final String MODELE = "vosk-fr-0.22";
    private static final int FREQUENCE = 16000;
    private static final int MAX_MS = 62_000;

    private final Context ctx;
    private final Sortie sortie;
    private final ExecutorService fil = Executors.newSingleThreadExecutor();
    private Model modele;
    private volatile Session session;

    private TextToSpeech tts;
    private volatile boolean ttsPret;
    private volatile String lotLecture = "";
    private int lots;

    Voix(Context ctx, Sortie sortie) {
        this.ctx = ctx.getApplicationContext();
        this.sortie = sortie;
    }

    private void emettre(String type, String evenement, String cle, Object valeur) {
        try {
            JSONObject o = new JSONObject().put("type", type).put("event", evenement);
            if (cle != null) o.put(cle, valeur);
            sortie.evenement(o);
        } catch (JSONException ignore) {
            // valeurs simples : n'arrive pas
        }
    }

    // ------------------------------------------------------------------ écoute

    private static final class Session {
        volatile boolean finir;
        volatile boolean annuler;
    }

    boolean enCours() {
        return session != null;
    }

    /** Démarre une écoute (le micro doit déjà être autorisé). */
    void ecouter() {
        if (session != null) return;
        Session s = new Session();
        session = s;
        fil.execute(() -> {
            try {
                boucle(s);
            } catch (Throwable t) { // bibliothèque native absente, mémoire insuffisante…
                emettre("voice", "error", "message", "La reconnaissance vocale n'a pas pu démarrer sur ce téléphone.");
            } finally {
                if (session == s) session = null;
            }
        });
    }

    /** « J'ai fini » : le texte déjà reconnu est envoyé. */
    void terminer() {
        Session s = session;
        if (s != null) s.finir = true;
    }

    /** Abandon : rien n'est envoyé. */
    void annuler() {
        Session s = session;
        if (s != null) s.annuler = true;
    }

    private Model modele() throws IOException {
        if (modele != null) return modele;
        File dossier = new File(ctx.getFilesDir(), MODELE);
        if (!new File(dossier, ".complet").isFile()) {
            emettre("voice", "preparing", null, null);
            File[] anciens = ctx.getFilesDir().listFiles((d, n) -> n.startsWith("vosk-fr"));
            if (anciens != null) for (File f : anciens) effacer(f);
            File tmp = new File(ctx.getFilesDir(), MODELE + ".tmp");
            effacer(tmp);
            copierActifs(ctx.getAssets(), "vosk-fr", tmp);
            if (!new File(tmp, ".complet").createNewFile() || !tmp.renameTo(dossier)) throw new IOException("copie du modèle");
        }
        LibVosk.setLogLevel(LogLevel.WARNINGS);
        modele = new Model(dossier.getAbsolutePath());
        return modele;
    }

    private void boucle(Session s) throws IOException {
        Model m = modele();
        if (s.annuler) {
            emettre("voice", "cancel", null, null);
            return;
        }
        int min = AudioRecord.getMinBufferSize(FREQUENCE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT);
        if (min <= 0) {
            emettre("voice", "error", "message", "Le micro n'est pas disponible.");
            return;
        }
        AudioRecord micro;
        try {
            micro = new AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION, FREQUENCE,
                    AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, Math.max(min, FREQUENCE));
        } catch (SecurityException e) {
            emettre("voice", "error", "message", "L'accès au micro a été refusé.");
            return;
        }
        if (micro.getState() != AudioRecord.STATE_INITIALIZED) {
            micro.release();
            emettre("voice", "error", "message", "Le micro est déjà utilisé par une autre application.");
            return;
        }
        try (Recognizer r = new Recognizer(m, FREQUENCE)) {
            // Fin de phrase : 8 s pour commencer à parler, 1,2 s de silence, 60 s de parole au plus.
            r.setEndpointerDelays(8f, 1.2f, 60f);
            short[] tampon = new short[FREQUENCE / 10]; // 100 ms
            micro.startRecording();
            emettre("voice", "listening", null, null);
            long debut = System.currentTimeMillis();
            String partiel = "";
            String texte = null;
            while (true) {
                if (s.annuler) {
                    emettre("voice", "cancel", null, null);
                    return;
                }
                int n = micro.read(tampon, 0, tampon.length);
                if (n < 0) {
                    emettre("voice", "error", "message", "Le micro s'est interrompu.");
                    return;
                }
                if (n == 0) continue;
                double somme = 0;
                for (int i = 0; i < n; i++) somme += (double) tampon[i] * tampon[i];
                double rms = Math.sqrt(somme / n) / 32768.0;
                emettre("voice", "level", "level", Math.min(1.0, rms / 0.08));
                boolean fin = r.acceptWaveForm(tampon, n);
                if (fin) {
                    texte = lire(r.getResult(), "text");
                    break;
                }
                String p = lire(r.getPartialResult(), "partial");
                if (!p.equals(partiel)) {
                    partiel = p;
                    emettre("voice", "partial", "text", p);
                }
                if (s.finir || System.currentTimeMillis() - debut > MAX_MS) {
                    texte = lire(r.getFinalResult(), "text");
                    break;
                }
            }
            if (texte.isEmpty()) emettre("voice", "nothing", null, null);
            else emettre("voice", "result", "text", texte);
        } finally {
            try {
                micro.stop();
            } catch (IllegalStateException ignore) {
                // déjà arrêté
            }
            micro.release();
        }
    }

    private static String lire(String json, String cle) {
        try {
            return new JSONObject(json).optString(cle, "").trim();
        } catch (JSONException e) {
            return "";
        }
    }

    private static void copierActifs(AssetManager a, String chemin, File dest) throws IOException {
        String[] enfants = a.list(chemin);
        if (enfants != null && enfants.length > 0) {
            if (!dest.isDirectory() && !dest.mkdirs()) throw new IOException("dossier " + dest);
            for (String e : enfants) copierActifs(a, chemin + "/" + e, new File(dest, e));
            return;
        }
        try (InputStream in = a.open(chemin); OutputStream out = new FileOutputStream(dest)) {
            byte[] b = new byte[256 * 1024];
            int r;
            while ((r = in.read(b)) > 0) out.write(b, 0, r);
        }
    }

    static void effacer(File f) {
        File[] enfants = f.listFiles();
        if (enfants != null) for (File e : enfants) effacer(e);
        //noinspection ResultOfMethodCallIgnored
        f.delete();
    }

    // ------------------------------------------------------------------ lecture à voix haute

    /** Prépare la synthèse tôt : la première lecture n'attend pas le moteur. */
    void preparerLecture() {
        if (tts != null) return;
        tts = new TextToSpeech(ctx, etat -> {
            if (etat != TextToSpeech.SUCCESS) return;
            int r = tts.setLanguage(Locale.FRANCE);
            if (r == TextToSpeech.LANG_MISSING_DATA || r == TextToSpeech.LANG_NOT_SUPPORTED) tts.setLanguage(Locale.FRENCH);
            tts.setSpeechRate(1.05f);
            tts.setOnUtteranceProgressListener(new UtteranceProgressListener() {
                @Override
                public void onStart(String id) {}

                @Override
                public void onDone(String id) {
                    if (id.equals(lotLecture)) emettre("speech", "done", null, null);
                }

                @Override
                @SuppressWarnings("deprecation")
                public void onError(String id) {
                    if (id.equals(lotLecture)) emettre("speech", "done", null, null);
                }
            });
            ttsPret = true;
        });
    }

    /** Lit le texte (déjà débarrassé de sa mise en forme par la page) ; false si impossible. */
    synchronized boolean lireTexte(String texte) {
        preparerLecture();
        if (!ttsPret || texte == null || texte.trim().isEmpty()) return false;
        tts.stop();
        List<String> morceaux = decouper(texte, Math.min(3000, TextToSpeech.getMaxSpeechInputLength() - 1));
        String lot = "l" + (++lots);
        for (int i = 0; i < morceaux.size(); i++) {
            String id = lot + "-" + i;
            if (i == morceaux.size() - 1) lotLecture = id;
            tts.speak(morceaux.get(i), TextToSpeech.QUEUE_ADD, new Bundle(), id);
        }
        return true;
    }

    synchronized void arreterLecture() {
        lotLecture = "";
        if (tts != null) tts.stop();
    }

    /** Découpe aux fins de phrase pour rester sous la limite du moteur. */
    static List<String> decouper(String texte, int max) {
        List<String> out = new ArrayList<>();
        StringBuilder cour = new StringBuilder();
        for (String p : texte.split("(?<=[.!?…:;])\\s+|\\n+")) {
            String phrase = p.trim();
            if (phrase.isEmpty()) continue;
            while (phrase.length() > max) {
                int coupe = phrase.lastIndexOf(' ', max);
                if (coupe < max / 2) coupe = max;
                if (cour.length() > 0) {
                    out.add(cour.toString());
                    cour.setLength(0);
                }
                out.add(phrase.substring(0, coupe).trim());
                phrase = phrase.substring(coupe).trim();
            }
            if (cour.length() + phrase.length() + 1 > max && cour.length() > 0) {
                out.add(cour.toString());
                cour.setLength(0);
            }
            if (cour.length() > 0) cour.append(' ');
            cour.append(phrase);
        }
        if (cour.length() > 0) out.add(cour.toString());
        return out;
    }

    /** Libère micro, modèle et synthèse (fin de l'activité). */
    void liberer() {
        annuler();
        arreterLecture();
        fil.execute(() -> {
            if (modele != null) {
                modele.close();
                modele = null;
            }
        });
        fil.shutdown();
        if (tts != null) {
            tts.shutdown();
            tts = null;
        }
    }
}
