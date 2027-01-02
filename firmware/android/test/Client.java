package dev.w1.upload;

import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.util.Arrays;

/** Test-only adapter. The production APK does not include this entry point. */
public final class Client {
    public static void main(String[] args) throws Exception {
        DataInputStream in = new DataInputStream(System.in);
        byte[] key = Wire.scan(in.readNBytes(128 * 128), 128, 128);
        byte[] status = in.readNBytes(16), nonce = in.readNBytes(16);
        int seconds = in.readInt();
        long version = in.readLong();
        byte[] app = in.readAllBytes();
        Wire wire = new Wire(key, status, nonce, seconds, version, app);
        Arrays.fill(key, (byte) 0);
        DataOutputStream out = new DataOutputStream(System.out);
        for (byte[] frame; (frame = wire.next(247)) != null;) {
            out.writeShort(frame.length);
            out.write(frame);
        }
        if (!wire.commitPrepared() || wire.matches(status)) throw new AssertionError();
        java.nio.ByteBuffer.wrap(status).order(java.nio.ByteOrder.LITTLE_ENDIAN)
                .putInt(8, app.length + 576).put(12, (byte) 1);
        if (!wire.matches(status)) throw new AssertionError();
        for (int at : new int[]{3, 4, 8, 12}) {
            status[at] ^= 1;
            if (wire.matches(status)) throw new AssertionError();
            status[at] ^= 1;
        }
        out.flush();
    }
}
