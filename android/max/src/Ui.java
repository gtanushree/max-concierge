package demo.max;

import android.content.Context;
import android.graphics.drawable.GradientDrawable;
import android.view.Gravity;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;

/** The few pieces of interface that the app and the saved-proof card share. */
final class Ui {
    static final int INK = 0xFF293142;
    static final int SOFT = 0xFF5A6272;
    static final int GREEN = 0xFF1F8E5A;
    static final int CARD = 0xFFF5F5F5;
    static final int AMBER_TINT = 0xFFFFF0D6;

    private Ui() {}

    static TextView text(LinearLayout parent, String value, int size, int color) {
        TextView view = new TextView(parent.getContext());
        view.setText(value);
        view.setTextSize(size);
        view.setTextColor(color);
        view.setPadding(0, dp(parent.getContext(), 5), 0, dp(parent.getContext(), 5));
        parent.addView(view);
        return view;
    }

    static LinearLayout card(LinearLayout parent, int color) {
        LinearLayout card = new LinearLayout(parent.getContext());
        card.setOrientation(LinearLayout.VERTICAL);
        int inside = dp(parent.getContext(), 18);
        card.setPadding(inside, inside, inside, inside);
        card.setBackground(rounded(parent.getContext(), color, 18));
        parent.addView(card, below(parent.getContext(), LinearLayout.LayoutParams.WRAP_CONTENT));
        return card;
    }

    static TextView button(LinearLayout parent, String label, boolean main, View.OnClickListener onClick) {
        TextView button = new TextView(parent.getContext());
        button.setText(label);
        button.setTextSize(17);
        button.setGravity(Gravity.CENTER);
        button.setTypeface(null, android.graphics.Typeface.BOLD);
        button.setTextColor(main ? 0xFFFFFFFF : 0xFF17704A);
        if (main) button.setBackground(rounded(parent.getContext(), GREEN, 12));
        button.setOnClickListener(onClick);
        parent.addView(button, below(parent.getContext(), dp(parent.getContext(), 54)));
        return button;
    }

    static GradientDrawable rounded(Context context, int color, int radius) {
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(color);
        shape.setCornerRadius(dp(context, radius));
        return shape;
    }

    private static LinearLayout.LayoutParams below(Context context, int height) {
        LinearLayout.LayoutParams size = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, height);
        size.topMargin = dp(context, 16);
        return size;
    }

    static int dp(Context context, int value) {
        return Math.round(value * context.getResources().getDisplayMetrics().density);
    }
}
