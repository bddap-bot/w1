package dev.w1.upload;

import android.content.Context;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;
import java.security.KeyStore;
import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

/** One private credential per installation. */
final class Owner {
    private static final String NAME = "W1";
    private static final String STORE = "AndroidKeyStore";

    static boolean present(Context c) {
        return c.getSharedPreferences(NAME, 0).contains("seed");
    }

    static void save(Context c, byte[] key) throws Exception {
        KeyGenerator generator = KeyGenerator.getInstance("AES", STORE);
        generator.init(new KeyGenParameterSpec.Builder(NAME,
                KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes("GCM").setEncryptionPaddings("NoPadding").build());
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.ENCRYPT_MODE, generator.generateKey());
        if (!c.getSharedPreferences(NAME, 0).edit()
                .putString("iv", Base64.encodeToString(cipher.getIV(), Base64.NO_WRAP))
                .putString("seed", Base64.encodeToString(cipher.doFinal(key), Base64.NO_WRAP))
                .commit()) throw new IllegalStateException("Could not save credential");
    }

    static byte[] load(Context c) throws Exception {
        var prefs = c.getSharedPreferences(NAME, 0);
        KeyStore store = KeyStore.getInstance(STORE);
        store.load(null);
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.DECRYPT_MODE, (SecretKey) store.getKey(NAME, null),
                new GCMParameterSpec(128, Base64.decode(prefs.getString("iv", ""), 0)));
        return cipher.doFinal(Base64.decode(prefs.getString("seed", ""), 0));
    }
}
