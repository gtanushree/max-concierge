package demo.samplestore;

import android.app.Activity;
import android.graphics.Color;
import android.graphics.Typeface;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.time.LocalDate;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.Locale;
import java.util.Random;

/** A made-up store standing in for a real one. Three screens, and nothing can be bought. */
public class StoreActivity extends Activity {
    private LinearLayout page;

    @Override
    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        showProduct();
    }

    private void showProduct() {
        newPage("Everyday running shoes");
        text("₹3,998", 24, Color.BLACK);
        text("Light, cushioned and easy to wash. Size UK 8.", 17, 0xFF6B645B);
        button("Buy now", v -> showPayment());
    }

    private void showPayment() {
        newPage("Payment");
        text("Everyday running shoes, ₹3,998", 17, 0xFF6B645B);
        text("No payment details are asked for or taken.", 17, 0xFF6B645B);
        button("Place order", v -> showConfirmed());
    }

    private void showConfirmed() {
        newPage("Order confirmed");
        int number = new Random().nextInt(90_000_000) + 10_000_000;
        LocalDate today = LocalDate.now(ZoneId.of("Asia/Kolkata"));
        row("Order number", "OD-" + number / 10_000 + "-" + String.format(Locale.ROOT, "%04d", number % 10_000), R.id.order_number);
        row("Item", "Everyday running shoes", R.id.order_item);
        row("Amount paid", "₹3,998", R.id.order_amount);
        row("Placed on", today.format(DateTimeFormatter.ofPattern("d MMMM yyyy", Locale.ENGLISH)), R.id.order_date);
    }

    private void newPage(String title) {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(0xFFF6F3EE);
        TextView notice = new TextView(this);
        notice.setText("Made-up store for the demo, standing in for Flipkart");
        notice.setTextColor(0xFFF6F3EE);
        notice.setBackgroundColor(0xFF1D1B19);
        notice.setGravity(Gravity.CENTER);
        notice.setPadding(dp(16), dp(8), dp(16), dp(10));
        root.addView(notice);
        page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setPadding(dp(24), dp(36), dp(24), dp(24));
        root.addView(page);
        setContentView(root);
        text("Sample Store", 16, 0xFFA33D1F);
        text(title, 30, Color.BLACK).setTypeface(Typeface.SERIF);
    }

    private TextView text(String value, int size, int color) {
        TextView view = new TextView(this);
        view.setText(value);
        view.setTextSize(size);
        view.setTextColor(color);
        view.setPadding(0, dp(6), 0, dp(6));
        page.addView(view);
        return view;
    }

    private void row(String label, String value, int id) {
        LinearLayout row = new LinearLayout(this);
        row.setPadding(0, dp(12), 0, dp(12));
        TextView name = new TextView(this);
        name.setText(label);
        name.setTextSize(16);
        TextView detail = new TextView(this);
        detail.setId(id);
        detail.setText(value);
        detail.setTextSize(16);
        detail.setTextColor(Color.BLACK);
        detail.setGravity(Gravity.END);
        detail.setTypeface(null, Typeface.BOLD);
        row.addView(name);
        row.addView(detail, new LinearLayout.LayoutParams(0, -2, 1));
        page.addView(row);
    }

    private void button(String label, View.OnClickListener onClick) {
        Button button = new Button(this);
        button.setText(label);
        button.setAllCaps(false);
        button.setTextSize(18);
        button.setTextColor(Color.WHITE);
        button.setBackgroundColor(0xFFA33D1F);
        button.setOnClickListener(onClick);
        LinearLayout.LayoutParams size = new LinearLayout.LayoutParams(-1, dp(56));
        size.topMargin = dp(24);
        page.addView(button, size);
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }
}
