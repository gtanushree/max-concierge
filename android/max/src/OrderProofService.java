package demo.max;

import android.accessibilityservice.AccessibilityService;
import android.content.SharedPreferences;
import android.graphics.PixelFormat;
import android.graphics.Typeface;
import android.util.Log;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.view.accessibility.AccessibilityEvent;
import android.view.accessibility.AccessibilityNodeInfo;
import android.widget.LinearLayout;
import java.time.LocalDate;
import java.time.format.DateTimeFormatter;
import java.time.format.DateTimeParseException;
import java.util.List;
import java.util.Locale;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * Saves proof of an order from a store's own app. It asks the screen for four named fields, which only exist on the
 * order confirmation; on any other screen, payment included, it finds nothing and reads nothing else.
 */
public class OrderProofService extends AccessibilityService {
    private static final String FIELD = "demo.samplestore:id/order_";
    private View card;
    private boolean saving;

    @Override
    protected void onServiceConnected() {
        look(); // Android can restart the service while the confirmation is already on screen
    }

    @Override
    public void onAccessibilityEvent(AccessibilityEvent event) {
        look();
    }

    private void look() {
        if (saving) return;
        SharedPreferences visit = Account.visit(this);
        String visitId = visit.getString("id", null);
        AccessibilityNodeInfo screen = getRootInActiveWindow();
        if (visitId == null || screen == null) return; // not from Maximize, or this order is already saved
        JSONObject order = readOrder(screen, visitId);
        if (order == null) return;

        String openedAt = visit.getString("opened_at", "");
        saving = true;
        Account.call("POST", "/orders", order, saved -> {
            saving = false;
            visit.edit().clear().apply(); // one visit, one order
            showSaved(saved, openedAt);
        }, problem -> {
            saving = false; // the visit is kept, so it tries again the next time this screen changes
            Log.w("Max", "Order not saved: " + problem);
        });
    }

    private JSONObject readOrder(AccessibilityNodeInfo screen, String visitId) {
        String number = field(screen, "number");
        String amount = field(screen, "amount");
        String date = field(screen, "date");
        String item = field(screen, "item");
        if (number == null || amount == null || date == null) return null;
        try {
            long rupees = Long.parseLong(amount.replaceAll("[₹,\\s]", ""));
            LocalDate day = LocalDate.parse(date, DateTimeFormatter.ofPattern("d MMMM yyyy", Locale.ENGLISH));
            return new JSONObject()
                    .put("brand", "flipkart")
                    .put("number", number)
                    .put("amount_paise", rupees * 100)
                    .put("ordered_on", day.toString())
                    .put("item", item != null && item.contains("shoes") ? "fashion" : JSONObject.NULL)
                    .put("source", "android")
                    .put("visit_id", visitId);
        } catch (NumberFormatException | DateTimeParseException | JSONException e) {
            return null; // the screen doesn't look as expected, so save nothing rather than a guess
        }
    }

    private static String field(AccessibilityNodeInfo screen, String name) {
        List<AccessibilityNodeInfo> found = screen.findAccessibilityNodeInfosByViewId(FIELD + name);
        return found.isEmpty() || found.get(0).getText() == null ? null : found.get(0).getText().toString();
    }

    private void showSaved(JSONObject order, String openedAt) {
        hideCard();
        LinearLayout frame = new LinearLayout(this);
        frame.setOrientation(LinearLayout.VERTICAL);
        int side = Ui.dp(this, 14);
        frame.setPadding(side, 0, side, side);
        LinearLayout box = Ui.card(frame, 0xFFFFFFFF);
        box.setElevation(Ui.dp(this, 10));
        Ui.text(box, "✓  Proof saved", 21, Ui.GREEN).setTypeface(null, Typeface.BOLD);
        Ui.text(box, "You came from Maximize on " + openedAt + ".", 15, Ui.SOFT);
        Ui.text(box, order.optString("store") + " order " + order.optString("number"), 17, Ui.INK);
        Ui.text(box, Account.amountOf(order), 17, Ui.INK);
        Ui.text(box, "Only these details are saved, not the screen.", 15, Ui.SOFT);
        Ui.button(box, "Close", false, v -> hideCard());

        WindowManager.LayoutParams place = new WindowManager.LayoutParams(
                WindowManager.LayoutParams.MATCH_PARENT,
                WindowManager.LayoutParams.WRAP_CONTENT,
                WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE,
                PixelFormat.TRANSLUCENT);
        place.gravity = Gravity.BOTTOM;
        place.windowAnimations = android.R.style.Animation_InputMethod;
        getSystemService(WindowManager.class).addView(frame, place);
        card = frame;
    }

    private void hideCard() {
        if (card != null) getSystemService(WindowManager.class).removeView(card);
        card = null;
    }

    @Override
    public void onInterrupt() {}
}
