package demo.max;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Typeface;
import android.os.Bundle;
import android.provider.Settings;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** Asks for permission in plain words, then opens the store so the visit is known. */
public class HomeActivity extends Activity {
    private static final String BRAND = "flipkart";
    private LinearLayout page;

    @Override
    protected void onResume() {
        super.onResume();
        refresh();
    }

    private void refresh() {
        Account.call("GET", "", null, this::show, this::showProblem);
    }

    private void show(JSONObject account) {
        newPage();
        boolean allowed = account.optJSONArray("protected").toString().contains("\"" + BRAND + "\"");
        if (allowed && serviceIsOn()) showHome(account);
        else showPermission(allowed);
    }

    private void showPermission(boolean allowed) {
        Ui.text(page, "Protect your cashback?", 27, Ui.INK).setTypeface(null, Typeface.BOLD);
        Ui.text(page, "If a store doesn’t track your order, your claim will already be filled in. To do that we save:", 16, Ui.SOFT);
        Ui.text(page, "✓  Order number, amount and date", 17, Ui.INK);
        Ui.text(page, "✓  Only from the order confirmation screen", 17, Ui.INK);
        Ui.text(page, "✓  Only if you came from Maximize", 17, Ui.INK);
        Ui.text(page, "✕  Never payment, OTP or bank screens", 17, Ui.INK);
        Ui.text(page, "This uses Android’s accessibility permission. To stop and delete what was saved, press “Turn protection off” here.", 16, Ui.SOFT);
        Ui.button(page, "Turn on", true, v -> {
            if (!serviceIsOn()) startActivity(new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS));
            else protect(true);
        });
        // The permission was turned off in Android's settings, which can't delete anything by itself.
        if (allowed) Ui.button(page, "Turn protection off", false, v -> protect(false));
    }

    private void showHome(JSONObject account) {
        Ui.text(page, "Max", 27, Ui.INK).setTypeface(null, Typeface.BOLD);
        Ui.text(page, "Your orders are protected.", 16, Ui.SOFT);
        JSONArray orders = account.optJSONArray("orders");
        for (int i = 0; i < orders.length(); i++) {
            JSONObject order = orders.optJSONObject(i);
            if (!BRAND.equals(order.optString("brand"))) continue;
            String status = order.optString("status");
            boolean ready = "file_now".equals(status);
            LinearLayout card = Ui.card(page, ready ? Ui.AMBER_TINT : Ui.CARD);
            Ui.text(card, order.optString("store") + (ready ? " cashback not tracked" : " order saved"), 18, Ui.INK)
                    .setTypeface(null, Typeface.BOLD);
            Ui.text(card, Account.amountOf(order), 16, Ui.INK);
            Ui.text(card, switch (status) {
                case "file_now" -> "Your claim is ready. Last day: " + order.optString("last_day");
                case "waiting" -> "If it hasn’t tracked by " + order.optString("file_from") + ", your claim will be ready.";
                case "claimed" -> "Claim sent " + order.optString("claimed_on") + ".";
                case "tracked" -> "Tracked.";
                default -> "The last day to claim has passed.";
            }, 16, Ui.SOFT);
        }
        Ui.button(page, "Shop at Flipkart, upto 6.7% cashback", true, v -> openStore());
        Ui.button(page, "Turn protection off", false, v -> protect(false));
    }

    private void openStore() {
        Account.call("POST", "/visits", json("brand", BRAND), visit -> {
            Account.visit(this).edit()
                    .putString("id", visit.optString("id"))
                    .putString("opened_at", visit.optString("opened_at"))
                    .apply();
            startActivity(getPackageManager().getLaunchIntentForPackage("demo.samplestore")
                    .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TASK));
        }, this::showProblem);
    }

    private void protect(boolean on) {
        Account.call("PUT", "/protection/" + BRAND, json("on", on), this::show, this::showProblem);
    }

    private void showProblem(String message) {
        newPage();
        Ui.text(page, "Can’t reach the demo server", 22, Ui.INK);
        Ui.text(page, message, 16, Ui.SOFT);
        Ui.button(page, "Try again", true, v -> refresh());
    }

    private boolean serviceIsOn() {
        String on = Settings.Secure.getString(getContentResolver(), Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES);
        return on != null && on.contains(getPackageName() + "/");
    }

    private void newPage() {
        page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        int side = Ui.dp(this, 24);
        page.setPadding(side, side, side, side);
        ScrollView scroll = new ScrollView(this);
        scroll.addView(page);
        setContentView(scroll);
        Ui.text(page, "Concept demo with sample data. Not a Maximize product.", 13, Ui.SOFT);
    }

    static JSONObject json(String key, Object value) {
        try {
            return new JSONObject().put(key, value);
        } catch (JSONException e) {
            throw new IllegalArgumentException(e);
        }
    }
}
