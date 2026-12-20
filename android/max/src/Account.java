package demo.max;

import android.content.Context;
import android.content.SharedPreferences;
import android.os.Handler;
import android.os.Looper;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.function.Consumer;
import org.json.JSONException;
import org.json.JSONObject;

/** The user's account on the demo server, which the website and the extension share. */
final class Account {
    private static final String SERVER = "http://10.0.2.2:8000/account"; // this computer, seen from the emulator
    private static final ExecutorService NETWORK = Executors.newSingleThreadExecutor();
    private static final Handler MAIN = new Handler(Looper.getMainLooper());

    private Account() {}

    static void call(String method, String path, JSONObject body, Consumer<JSONObject> onDone, Consumer<String> onError) {
        NETWORK.execute(() -> {
            try {
                JSONObject result = send(method, path, body);
                MAIN.post(() -> onDone.accept(result));
            } catch (IOException | JSONException e) {
                MAIN.post(() -> onError.accept(e.getMessage()));
            }
        });
    }

    private static JSONObject send(String method, String path, JSONObject body) throws IOException, JSONException {
        HttpURLConnection connection = (HttpURLConnection) new URL(SERVER + path).openConnection();
        connection.setRequestMethod(method);
        connection.setConnectTimeout(5000);
        connection.setReadTimeout(5000);
        if (body != null) {
            connection.setDoOutput(true);
            connection.setRequestProperty("Content-Type", "application/json");
            connection.getOutputStream().write(body.toString().getBytes(StandardCharsets.UTF_8));
        }
        boolean ok = connection.getResponseCode() < 400;
        try (InputStream in = ok ? connection.getInputStream() : connection.getErrorStream()) {
            JSONObject result = new JSONObject(new String(in.readAllBytes(), StandardCharsets.UTF_8));
            if (!ok) throw new IOException(result.optString("detail", "Something went wrong"));
            return result;
        } finally {
            connection.disconnect();
        }
    }

    /** "₹3,998, cashback up to ₹267", or just the amount when the rate isn't known. */
    static String amountOf(JSONObject order) {
        String amount = order.optString("amount");
        return order.isNull("cashback") ? amount : amount + ", cashback up to " + order.optString("cashback");
    }

    /** The visit the user last started from Maximize, until its order is saved. */
    static SharedPreferences visit(Context context) {
        return context.getSharedPreferences("visit", Context.MODE_PRIVATE);
    }
}
