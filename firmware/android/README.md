# W1 Upload for Android

The phone needs Android 13 or newer, a rear camera and Bluetooth LE. Build the test APK with JDK 21, Android SDK platform 36, build tools 35.0.1, Bash, curl, zip, unzip and sha256sum. Set `ANDROID_HOME` to the SDK. From the repository root run

```sh
bash firmware/android/build.sh
```

The script checks the downloaded ZXing and Bouncy Castle libraries, shrinks the app with R8 and signs `firmware/target/android/w1-upload.apk` with a local debug key. Keep that key to install updates over this build. Use this build for testing with disposable credentials. Keep release signing separate.

## Use

1. Follow the [enrollment gesture](../README.md#recovery-and-ownership). Tap **Scan watch QR**, allow the camera, tap again and center the code. Keep it private. Wait for **Enrolled** before pressing KEY3.
2. The app saves one credential encrypted under Android Keystore. Scanning a replacement, losing the phone or removing the app may leave you needing a watch reset. Anyone who can operate the unlocked app can authorize an upload. The app has no network permission.
3. For a new app, copy `a.bin` and `b.bin` from `firmware/target/clock` to the phone. Pick both files and enter a new version. Use only code you trust. The client signs the binary for the slot the watch requests. A failed trial can still spend the version.
4. Open BLE on just one watch. On the installed clock press KEY3 on the minutes page. Tap **Set local time** or **Set time and upload**. Grant Nearby devices access and tap again if prompted. Leave the app open. Check the watch after the staging receipt or any interruption. Time can change even if the upload fails.

See the [protocol](../ble/README.md#host) for receipt limitations. A peer can impersonate the watch. The phone requests high connection priority and uses the [negotiated MTU](https://developer.android.com/reference/android/bluetooth/BluetoothGatt#requestMtu(int)) up to 247. Below 75 the time command cannot fit.

## Simulation

After `make release-images` in the firmware environment and the APK build, run `bash firmware/android/test/run.sh` with JDK 21 on the path. This runs the client classes on the JVM. It needs no phone or Bluetooth adapter.

For the Android runtime check, compile [Client.java](test/Client.java) against the same classes and ZXing. Run D8 on just that test class and put the resulting driver jar and APK on a disposable emulator. Pass the command that runs `app_process / dev.w1.upload.Client` with both on its class path as the arguments to [phone.py](test/phone.py). Use binary standard input and output. The driver is separate from the app.

Both checks feed the client's QR decoder the watch framebuffer, then pass the connection status and nonce, a fixed local time and the slot binary to the same [encoder](Wire.java) as the app. The [packet simulator](../ble/README.md#packet-simulation) checks every write against the Rust CLI and sends the phone bytes to the installed loader. The radio peer and transport callbacks are modeled. Camera optics, storage on a phone, Android GATT scheduling and RF still need a hardware run.
