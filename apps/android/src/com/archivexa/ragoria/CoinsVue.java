// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
package com.archivexa.ragoria;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RectF;
import android.util.TypedValue;
import android.view.HapticFeedbackConstants;
import android.view.MotionEvent;
import android.view.View;

/**
 * Recadrage d'une page (ADR-0051) : la photo, le contour proposé et quatre poignées à faire glisser.
 * Pendant le geste, une loupe montre l'endroit exact sous le doigt. Contour croisé : trait rouge.
 */
final class CoinsVue extends View {
    interface Changement {
        void coins(boolean valide);
    }

    private static final int OR = 0xFFF4F4F5;
    private static final int ROUGE = 0xFFE5484D;

    private Bitmap image;
    private float[] coins = new float[8]; // en pixels de l'image affichée
    private final RectF cadre = new RectF();
    private float echelle = 1;
    private int actif = -1;
    private float decalX, decalY; // écart doigt-poignée : le doigt ne cache pas le coin
    private float doigtX, doigtY;
    private Changement changement;

    private final Paint pinceauImage = new Paint(Paint.FILTER_BITMAP_FLAG | Paint.ANTI_ALIAS_FLAG);
    private final Paint voile = new Paint();
    private final Paint trait = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint poignee = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint anneau = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path contour = new Path();
    private final Path rond = new Path();

    CoinsVue(Context c) {
        super(c);
        voile.setColor(0xB3000000);
        trait.setStyle(Paint.Style.STROKE);
        trait.setStrokeWidth(dp(2));
        trait.setStrokeJoin(Paint.Join.ROUND);
        poignee.setColor(0xF2FFFFFF);
        anneau.setStyle(Paint.Style.STROKE);
        anneau.setStrokeWidth(dp(2.5f));
        setContentDescription("Recadrage de la page : faites glisser les quatre coins sur les bords de la feuille.");
    }

    private float dp(float v) {
        return TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v, getResources().getDisplayMetrics());
    }

    void definir(Bitmap image, float[] coins, Changement changement) {
        this.image = image;
        this.coins = coins.clone();
        this.changement = changement;
        recalculer();
        invalidate();
    }

    void coins(float[] c) {
        coins = c.clone();
        invalidate();
        if (changement != null) changement.coins(Feuille.convexe(coins));
    }

    float[] coins() {
        return coins.clone();
    }

    @Override
    protected void onSizeChanged(int w, int h, int ow, int oh) {
        recalculer();
    }

    private void recalculer() {
        if (image == null || getWidth() == 0) return;
        float marge = dp(28);
        float lw = getWidth() - 2 * marge, lh = getHeight() - 2 * marge;
        echelle = Math.min(lw / image.getWidth(), lh / image.getHeight());
        float w = image.getWidth() * echelle, h = image.getHeight() * echelle;
        float x = (getWidth() - w) / 2, y = (getHeight() - h) / 2;
        cadre.set(x, y, x + w, y + h);
    }

    private float ex(int i) {
        return cadre.left + coins[2 * i] * echelle;
    }

    private float ey(int i) {
        return cadre.top + coins[2 * i + 1] * echelle;
    }

    @Override
    protected void onDraw(Canvas c) {
        if (image == null) return;
        c.drawBitmap(image, null, cadre, pinceauImage);
        contour.reset();
        contour.moveTo(ex(0), ey(0));
        for (int i = 1; i < 4; i++) contour.lineTo(ex(i), ey(i));
        contour.close();
        // Hors de la feuille : assombri, pour voir d'un coup d'œil ce qui sera gardé.
        c.save();
        c.clipOutPath(contour);
        c.drawRect(cadre, voile);
        c.restore();
        boolean valide = Feuille.convexe(coins);
        trait.setColor(valide ? OR : ROUGE);
        c.drawPath(contour, trait);
        anneau.setColor(valide ? OR : ROUGE);
        for (int i = 0; i < 4; i++) {
            float r = dp(i == actif ? 14 : 11);
            c.drawCircle(ex(i), ey(i), r, poignee);
            c.drawCircle(ex(i), ey(i), r, anneau);
        }
        if (actif >= 0) loupe(c);
    }

    /** Loupe ×2,5 en haut de l'écran, du côté opposé au doigt. */
    private void loupe(Canvas c) {
        float r = dp(58);
        float cx = ex(actif) < getWidth() / 2f ? getWidth() - r - dp(16) : r + dp(16);
        float cy = r + dp(16);
        rond.reset();
        rond.addCircle(cx, cy, r, Path.Direction.CW);
        c.save();
        c.clipPath(rond);
        c.drawColor(Color.BLACK);
        float z = 2.5f;
        c.translate(cx - ex(actif) * z, cy - ey(actif) * z);
        c.scale(z, z);
        c.drawBitmap(image, null, cadre, pinceauImage);
        c.drawPath(contour, trait);
        c.restore();
        anneau.setColor(OR);
        c.drawCircle(cx, cy, r, anneau);
        c.drawLine(cx - dp(8), cy, cx + dp(8), cy, anneau);
        c.drawLine(cx, cy - dp(8), cx, cy + dp(8), anneau);
    }

    @Override
    public boolean onTouchEvent(MotionEvent e) {
        if (image == null) return false;
        doigtX = e.getX();
        doigtY = e.getY();
        switch (e.getActionMasked()) {
            case MotionEvent.ACTION_DOWN: {
                float meilleur = dp(44);
                actif = -1;
                for (int i = 0; i < 4; i++) {
                    float d = (float) Math.hypot(ex(i) - doigtX, ey(i) - doigtY);
                    if (d < meilleur) {
                        meilleur = d;
                        actif = i;
                    }
                }
                if (actif < 0) return false;
                decalX = ex(actif) - doigtX;
                decalY = ey(actif) - doigtY;
                getParent().requestDisallowInterceptTouchEvent(true);
                performHapticFeedback(HapticFeedbackConstants.CLOCK_TICK);
                invalidate();
                return true;
            }
            case MotionEvent.ACTION_MOVE:
                if (actif < 0) return false;
                float x = (doigtX + decalX - cadre.left) / echelle;
                float y = (doigtY + decalY - cadre.top) / echelle;
                coins[2 * actif] = Math.max(0, Math.min(image.getWidth(), x));
                coins[2 * actif + 1] = Math.max(0, Math.min(image.getHeight(), y));
                invalidate();
                return true;
            case MotionEvent.ACTION_UP:
            case MotionEvent.ACTION_CANCEL:
                if (actif < 0) return false;
                actif = -1;
                invalidate();
                if (changement != null) changement.coins(Feuille.convexe(coins));
                performClick();
                return true;
            default:
                return actif >= 0;
        }
    }

    @Override
    public boolean performClick() {
        return super.performClick();
    }
}
