-keep public class dev.w1.upload.Main { public *; }
-keep public class dev.w1.upload.Scan { public *; }
-keep class dev.w1.upload.Wire { *; }
# Android EnumMap looks up this method by name when decoding a QR.
-keepclassmembers enum * { public static **[] values(); }
