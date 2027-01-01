// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
package com.archivexa.ragoria;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;

import java.io.File;
import java.io.FileNotFoundException;
import java.util.List;

/**
 * Photos du scanner : l'application Appareil photo écrit dans le dossier privé de Ragoria
 * (cache/photos), jamais dans la galerie. Seul ce dossier est servi, en lecture et écriture,
 * et uniquement aux applications à qui l'accès a été donné pour une photo précise.
 */
public final class FichiersProvider extends ContentProvider {
    static final String AUTORITE = "com.archivexa.ragoria.fichiers";

    static File dossierPhotos(Context c) {
        File d = new File(c.getCacheDir(), "photos");
        //noinspection ResultOfMethodCallIgnored
        d.mkdirs();
        return d;
    }

    static Uri uri(File photo) {
        return new Uri.Builder().scheme("content").authority(AUTORITE).appendPath("photos").appendPath(photo.getName()).build();
    }

    private File fichier(Uri uri) throws FileNotFoundException {
        List<String> s = uri.getPathSegments();
        if (s.size() != 2 || !"photos".equals(s.get(0))) throw new FileNotFoundException("chemin refusé");
        String nom = s.get(1);
        if (nom.isEmpty() || nom.startsWith(".") || nom.contains("/") || nom.contains("\\")) throw new FileNotFoundException("nom refusé");
        Context c = getContext();
        if (c == null) throw new FileNotFoundException("contexte absent");
        return new File(dossierPhotos(c), nom);
    }

    @Override
    public boolean onCreate() {
        return true;
    }

    @Override
    public String getType(Uri uri) {
        return "image/jpeg";
    }

    @Override
    public ParcelFileDescriptor openFile(Uri uri, String mode) throws FileNotFoundException {
        return ParcelFileDescriptor.open(fichier(uri), ParcelFileDescriptor.parseMode(mode));
    }

    @Override
    public Cursor query(Uri uri, String[] projection, String selection, String[] args, String sort) {
        File f;
        try {
            f = fichier(uri);
        } catch (FileNotFoundException e) {
            return null;
        }
        MatrixCursor c = new MatrixCursor(new String[] {OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE});
        c.addRow(new Object[] {f.getName(), f.length()});
        return c;
    }

    @Override
    public Uri insert(Uri uri, ContentValues values) {
        throw new UnsupportedOperationException();
    }

    @Override
    public int delete(Uri uri, String selection, String[] args) {
        throw new UnsupportedOperationException();
    }

    @Override
    public int update(Uri uri, ContentValues values, String selection, String[] args) {
        throw new UnsupportedOperationException();
    }
}
