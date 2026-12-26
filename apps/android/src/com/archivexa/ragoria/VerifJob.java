// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
package com.archivexa.ragoria;

import android.app.job.JobParameters;
import android.app.job.JobService;

/** Vérification quotidienne d'une nouvelle version (ADR-0052) : une notification, rien d'autre. */
public final class VerifJob extends JobService {
    private Thread travail;

    @Override
    public boolean onStartJob(JobParameters p) {
        travail = new Thread(() -> {
            try {
                Annonce a = MiseAJour.chercher(this);
                if (a != null) MiseAJour.notifier(this, a);
            } catch (MiseAJour.Echec ignore) {
                // pas de réseau ou site indisponible : nouvel essai au prochain passage
            }
            jobFinished(p, false);
        }, "ragoria-verification");
        travail.start();
        return true;
    }

    @Override
    public boolean onStopJob(JobParameters p) {
        if (travail != null) travail.interrupt();
        return true;
    }
}
