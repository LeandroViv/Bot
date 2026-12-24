package com.vera.app;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;

import java.io.File;

/**
 * Sirve el archivo .m3u a Levyra por content:// (ACTION_VIEW).
 *
 * POR QUE: Levyra importa playlists ORDENADAS desde un archivo M3U
 * (`playlistFileRequest` exige ACTION_VIEW + content:// + mime de playlist).
 * Con texto plano (ACTION_SEND) lo toma como una BUSQUEDA y arma su propia cola
 * con versiones; con el M3U importa la lista tal cual, en orden.
 */
public class PlaylistProvider extends ContentProvider {
    public static final String AUTHORITY = "com.vera.app.playlist";

    @Override
    public boolean onCreate() {
        return true;
    }

    @Override
    public ParcelFileDescriptor openFile(Uri uri, String mode)
            throws java.io.FileNotFoundException {
        return ParcelFileDescriptor.open(new File(uri.getPath()),
                ParcelFileDescriptor.MODE_READ_ONLY);
    }

    @Override
    public String getType(Uri uri) {
        return "audio/x-mpegurl";
    }

    @Override
    public Cursor query(Uri uri, String[] projection, String selection,
                        String[] selectionArgs, String sortOrder) {
        File f = new File(uri.getPath());
        String[] cols = {OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE};
        MatrixCursor c = new MatrixCursor(cols, 1);
        c.addRow(new Object[]{f.getName(), f.length()});
        return c;
    }

    @Override
    public Uri insert(Uri uri, ContentValues values) {
        return null;
    }

    @Override
    public int delete(Uri uri, String selection, String[] selectionArgs) {
        return 0;
    }

    @Override
    public int update(Uri uri, ContentValues values, String selection,
                      String[] selectionArgs) {
        return 0;
    }
}
