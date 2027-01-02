package dev.w1.upload;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.bluetooth.*;
import android.bluetooth.le.*;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Bundle;
import android.os.Handler;
import android.os.ParcelUuid;
import android.text.InputType;
import android.view.WindowInsets;
import android.view.WindowManager;
import android.widget.*;
import java.io.InputStream;
import java.time.LocalTime;
import java.util.Arrays;
import java.util.HashMap;
import java.util.List;

/** Foreground only. All UI, scanner and GATT callbacks share the main looper. */
public final class Main extends Activity {
    private final Handler handler = new Handler(android.os.Looper.getMainLooper());
    private final byte[][] files = new byte[2][];
    private final Button[] pick = new Button[2];
    private TextView message;
    private EditText version;
    private LinearLayout layout;
    private Connection active;

    private Button button(String label, Runnable action) {
        Button b = new Button(this);
        b.setText(label);
        b.setAllCaps(false);
        b.setOnClickListener(v -> action.run());
        layout.addView(b);
        return b;
    }

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        var scroll = new ScrollView(this);
        layout = new LinearLayout(this);
        layout.setOrientation(LinearLayout.VERTICAL);
        int pad = (int) (20 * getResources().getDisplayMetrics().density);
        scroll.setOnApplyWindowInsetsListener((v, insets) -> {
            var i = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
            v.setPadding(i.left + pad, i.top + pad, i.right + pad, i.bottom + pad);
            return insets;
        });
        scroll.addView(layout);
        setContentView(scroll);
        message = new TextView(this);
        message.setTextSize(18);
        message.setText(Owner.present(this) ? "Enrolled. Open BLE on the watch."
                : "Scan the code on the watch in private.");
        layout.addView(message);
        button("Scan watch QR", () -> {
            if (Owner.present(this)) {
                new AlertDialog.Builder(this).setMessage("Replace this phone’s credential? "
                        + "You will need a backup or a watch reset to regain access to the previous watch.")
                        .setPositiveButton("Replace", (d, i) -> scan()).setNegativeButton("Cancel", null).show();
            } else scan();
        });
        button("Set local time", () -> start(false));
        for (int n = 0; n < 2; n++) {
            int slot = n;
            pick[n] = button("Choose " + (n == 0 ? "a.bin" : "b.bin"), () ->
                    startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT)
                            .addCategory(Intent.CATEGORY_OPENABLE).setType("*/*")
                            .putExtra(Intent.EXTRA_LOCAL_ONLY, true), slot));
        }
        version = new EditText(this);
        version.setHint("New app version");
        version.setInputType(InputType.TYPE_CLASS_NUMBER);
        layout.addView(version);
        button("Set time and upload", () -> start(true));
        button("Stop", () -> { if (active != null) active.finishLink("Stopped."); });
    }

    private boolean allowed(String... permissions) {
        for (String p : permissions) {
            if (checkSelfPermission(p) != PackageManager.PERMISSION_GRANTED) {
                requestPermissions(permissions, 4);
                message.setText("Allow access, then tap again.");
                return false;
            }
        }
        return true;
    }

    private void scan() {
        if (allowed(Manifest.permission.CAMERA))
            startActivityForResult(new Intent(this, Scan.class), 2);
    }

    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (result != RESULT_OK) return;
        if (request == 2) {
            message.setText("Enrolled. Press KEY3 on the watch to open BLE.");
            return;
        }
        files[request] = null;
        String name = request == 0 ? "a.bin" : "b.bin";
        pick[request].setText("Choose " + name);
        busy(true);
        message.setText("Reading " + name + "…");
        new Thread(() -> {
            byte[] bytes = null;
            try (InputStream input = getContentResolver().openInputStream(data.getData())) {
                byte[] app = input.readNBytes(Wire.MAX + 1);
                if (app.length >= 10 && app.length <= Wire.MAX) bytes = app;
            } catch (Exception ignored) {
                bytes = null;
            }
            byte[] selected = bytes;
            runOnUiThread(() -> {
                if (isDestroyed()) return;
                busy(false);
                files[request] = selected;
                if (selected == null) {
                    message.setText("Could not load " + name + ". Check the file and slot size.");
                } else {
                    message.setText("Loaded " + name);
                    pick[request].setText(name + "  ·  " + selected.length + " bytes");
                }
            });
        }).start();
    }

    private void busy(boolean value) {
        for (int i = 1; i < layout.getChildCount() - 1; i++) layout.getChildAt(i).setEnabled(!value);
        if (value) getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        else getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
    }

    private void start(boolean upload) {
        if (active != null) return;
        if (!Owner.present(this)) {
            message.setText("Scan the watch first.");
            return;
        }
        long v = 0;
        if (upload) {
            try {
                v = Long.parseLong(version.getText().toString());
                if (v < 1 || v > 0xffffffffL || files[0] == null || files[1] == null)
                    throw new IllegalArgumentException();
            } catch (IllegalArgumentException e) {
                message.setText("Choose both binaries and enter a positive 32-bit version.");
                return;
            }
        }
        if (!allowed(Manifest.permission.BLUETOOTH_SCAN, Manifest.permission.BLUETOOTH_CONNECT)) return;
        active = new Connection(v);
        busy(true);
        active.begin();
    }

    @Override protected void onStop() {
        if (active != null) active.finishLink("Interrupted.");
        super.onStop();
    }

    private final class Connection extends BluetoothGattCallback {
        final long number;
        final HashMap<String, BluetoothDevice> found = new HashMap<>();
        BluetoothLeScanner scanner;
        BluetoothGatt link;
        BluetoothGattCharacteristic status, nonce, write;
        int mtu;
        Wire wire;
        byte[] initial;
        final Runnable timeout = () -> finishLink("Connection timed out.");

        Connection(long version) { number = version; }

        final ScanCallback results = new ScanCallback() {
            @Override public void onScanResult(int type, ScanResult result) {
                if (active == Connection.this)
                    found.put(result.getDevice().getAddress(), result.getDevice());
            }
            @Override public void onScanFailed(int error) { finishLink("Scan failed. Try again."); }
        };

        void begin() {
            message.setText("Looking for one watch…");
            try {
                scanner = getSystemService(BluetoothManager.class).getAdapter().getBluetoothLeScanner();
                scanner.startScan(List.of(new ScanFilter.Builder()
                        .setServiceUuid(new ParcelUuid(Wire.SERVICE)).build()),
                        new ScanSettings.Builder().setScanMode(ScanSettings.SCAN_MODE_LOW_LATENCY)
                                .build(), results);
                handler.postDelayed(this::connect, 5000);
            } catch (RuntimeException e) {
                finishLink("Check Bluetooth and Nearby devices access.");
            }
        }

        void connect() {
            if (active != this) return;
            try {
                scanner.stopScan(results);
                scanner = null;
                if (found.size() != 1) {
                    finishLink("Found " + found.size() + " watches. Open BLE on just one.");
                    return;
                }
                message.setText("Connecting…");
                link = found.values().iterator().next().connectGatt(Main.this, false, this,
                        BluetoothDevice.TRANSPORT_LE, BluetoothDevice.PHY_LE_1M_MASK, handler);
                check(link != null);
            } catch (RuntimeException e) {
                finishLink("Could not connect.");
            }
        }

        void finishLink(String result) {
            if (active != this) return;
            active = null;
            handler.removeCallbacks(timeout);
            try {
                if (scanner != null) scanner.stopScan(results);
                if (link != null) {
                    try {
                        link.disconnect();
                    } finally {
                        link.close();
                    }
                }
            } catch (SecurityException ignored) {
                // Nearby device access was revoked during the session.
            }
            message.setText(wire != null && wire.commitPrepared() ?
                    "The trial may be staged. Check the watch before retrying." : result);
            busy(false);
        }

        boolean check(boolean ok) {
            if (active != this) return false;
            if (!ok) finishLink("Link failed. Check the watch before retrying.");
            else {
                handler.removeCallbacks(timeout);
                handler.postDelayed(timeout, 30000);
            }
            return ok;
        }

        @Override public void onConnectionStateChange(BluetoothGatt g, int code, int state) {
            if (!check(code == 0 && state == BluetoothProfile.STATE_CONNECTED)) return;
            g.requestConnectionPriority(BluetoothGatt.CONNECTION_PRIORITY_HIGH);
            check(g.requestMtu(247));
        }

        @Override public void onMtuChanged(BluetoothGatt g, int size, int code) {
            if (mtu != 0 || !check(code == 0 && size >= 75)) return;
            mtu = size;
            check(g.discoverServices());
        }

        @Override public void onServicesDiscovered(BluetoothGatt g, int code) {
            BluetoothGattService service = g.getService(Wire.SERVICE);
            if (!check(code == 0 && service != null)) return;
            status = service.getCharacteristic(Wire.STATUS);
            nonce = service.getCharacteristic(Wire.NONCE);
            write = service.getCharacteristic(Wire.WRITE);
            check(status != null && nonce != null && write != null && g.readCharacteristic(status));
        }

        @Override public void onCharacteristicRead(BluetoothGatt g, BluetoothGattCharacteristic c,
                                                    byte[] value, int code) {
            if (!check(code == 0)) return;
            if (c == status && wire != null) {
                if (check(wire.matches(value))) {
                    wire = null;
                    finishLink("Watch reported version " + number + " staged. Check the trial boot.");
                }
            } else if (c == status && initial == null && value.length == 16) {
                initial = value;
                check(g.readCharacteristic(nonce));
            } else if (c == nonce && initial != null && wire == null) {
                try {
                    byte[] key = Owner.load(Main.this);
                    try {
                        byte[] app = number == 0 ? null : files[initial[3] == 'a' ? 0 : 1];
                        wire = new Wire(key, initial, value, LocalTime.now().toSecondOfDay(), number, app);
                    } finally {
                        Arrays.fill(key, (byte) 0);
                    }
                    send();
                } catch (IllegalArgumentException e) {
                    finishLink(e.getMessage());
                } catch (Exception e) {
                    finishLink("Could not sign. Check enrollment.");
                }
            } else check(false);
        }

        void send() {
            byte[] frame = wire.next(mtu);
            if (frame != null) {
                if (number != 0) message.setText(wire.commitPrepared() ? "Awaiting receipt…"
                        : "Sending version " + number + "  ·  " + wire.progress() + "%");
                check(link.writeCharacteristic(write, frame,
                        BluetoothGattCharacteristic.WRITE_TYPE_DEFAULT) == BluetoothStatusCodes.SUCCESS);
            } else if (number != 0) check(link.readCharacteristic(status));
            else finishLink("Watch acknowledged the time.");
        }

        @Override public void onCharacteristicWrite(BluetoothGatt g, BluetoothGattCharacteristic c, int code) {
            if (check(code == 0 && c == write && wire != null)) send();
        }
    }
}
