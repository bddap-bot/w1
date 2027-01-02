package dev.w1.upload;

import com.google.zxing.BinaryBitmap;
import com.google.zxing.PlanarYUVLuminanceSource;
import com.google.zxing.ReaderException;
import com.google.zxing.common.HybridBinarizer;
import com.google.zxing.qrcode.QRCodeReader;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Arrays;
import java.util.UUID;

import org.bouncycastle.math.ec.rfc8032.Ed25519;

/** One authenticated clock write and, optionally, an image and commit. */
final class Wire {
    static final int MAX = 0x50000 - 512;
    static final UUID SERVICE = id(0), NONCE = id(1), STATUS = id(2), WRITE = id(3);

    private static UUID id(int n) {
        return UUID.fromString("e78304a" + n + "-6724-4f1a-8c3d-257e6ac05694");
    }

    static byte[] scan(byte[] y, int width, int height) throws ReaderException {
        var source = new PlanarYUVLuminanceSource(y, width, height, 0, 0, width, height, false);
        String text = new QRCodeReader().decode(new BinaryBitmap(new HybridBinarizer(source))).getText();
        if (!text.matches("w1d:[0-9a-f]{64}")) throw new IllegalArgumentException("Invalid W1 code");
        byte[] key = new byte[32];
        for (int i = 0; i < 32; i++) {
            key[i] = (byte) Integer.parseInt(text.substring(4 + i*2, 6 + i*2), 16);
        }
        requireRandom(key, 32);
        return key;
    }

    private static void requireRandom(byte[] bytes, int length) {
        if (bytes.length == length) {
            int zero = 0, ones = 0;
            for (byte b : bytes) {
                zero |= b;
                ones |= ~b;
            }
            if (zero != 0 && ones != 0) return;
        }
        throw new IllegalArgumentException("Invalid credential or challenge");
    }

    private static ByteBuffer le(byte[] bytes) {
        return ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN);
    }

    private static byte[] ascii(String s) {
        return s.getBytes(StandardCharsets.US_ASCII);
    }

    private static void proof(byte[] key, String domain, byte[] nonce, byte[] data,
                              int start, int length, byte[] out, int at) throws Exception {
        var hash = MessageDigest.getInstance("SHA-256");
        hash.update(ascii(domain));
        hash.update(nonce);
        hash.update(data, start, length);
        Ed25519.sign(key, 0, hash.digest(), 0, 32, out, at);
    }

    private final byte[] time = new byte[72];
    private final byte[] image;
    private final byte[] receipt;
    private int offset = -1;

    Wire(byte[] key, byte[] status, byte[] nonce, int seconds, long version, byte[] app)
            throws Exception {
        requireRandom(key, 32);
        requireRandom(nonce, 16);
        if (status.length != 16 || status[0] != 'W' || status[1] != '1' || status[2] != 1
                || (status[3] != 'a' && status[3] != 'b') || le(status).getLong(8) != 0
                || seconds < 0 || seconds >= 86400)
            throw new IllegalArgumentException("Expected a fresh W1 connection");
        le(time).putInt(-1).putInt(seconds);
        proof(key, "W1D-TIME-1\0", nonce, time, 4, 4, time, 8);
        receipt = status.clone();
        if (app == null) {
            image = null;
            return;
        }

        long floor = Integer.toUnsignedLong(le(status).getInt(4));
        if (version <= floor || version > 0xffffffffL)
            throw new IllegalArgumentException("Choose a version above " + floor);
        int base = status[3] == 'a' ? 0x40200 : 0x90200;
        if (app.length < 10 || app.length > MAX) throw new IllegalArgumentException("Invalid app size");
        int sp = le(app).getInt(), pc = le(app).getInt(4);
        if (sp <= 0x20000000 || sp > 0x20040000 || (sp & 7) != 0
                || (pc & 1) == 0 || pc < base + 9 || pc >= base + app.length)
            throw new IllegalArgumentException("Check the binary for slot " + (char) status[3]);

        image = new byte[576 + app.length];
        le(image).position(128).put(ascii("W1D-APP1")).putInt(app.length).putInt((int) version)
                .putInt(base).put(MessageDigest.getInstance("SHA-256").digest(app));
        Ed25519.sign(key, 0, image, 128, 448, image, 64);
        proof(key, "W1D-GATT-1\0", nonce, image, 64, 512, image, 0);
        System.arraycopy(app, 0, image, 576, app.length);
        le(receipt).putInt(8, image.length).put(12, (byte) 1);
    }

    /** Call only after the previous write has been acknowledged. */
    byte[] next(int mtu) {
        if (mtu < 75) throw new IllegalArgumentException("Need ATT MTU 75 or larger");
        if (offset == -1) {
            offset = 0;
            return time;
        }
        if (image == null || offset > image.length) return null;
        int n = Math.min(Math.min(247, mtu) - 7, image.length - offset);
        byte[] frame = new byte[n + 4];
        le(frame).putInt(offset).put(image, offset, n);
        offset += Math.max(1, n);
        return frame;
    }

    boolean commitPrepared() { return image != null && offset > image.length; }
    boolean matches(byte[] value) { return commitPrepared() && Arrays.equals(receipt, value); }
    int progress() { return image == null ? 0 : 100 * offset / image.length; }
}
