#!/usr/bin/env bash
# JDK 21, Android SDK platform 36, build tools 35.0.1, curl, zip and unzip.
set -euo pipefail
cd "$(dirname "$0")"
tools=${BUILD_TOOLS:-"$ANDROID_HOME/build-tools/35.0.1"}
platform="$ANDROID_HOME/platforms/android-36/android.jar"
cache=${W1_CACHE:-"${XDG_CACHE_HOME:-$HOME/.cache}/w1-android"}
out="$PWD/../target/android"
mkdir -p "$cache" "$out"
dependency() {
    local file="$cache/${3:-${1##*/}}"
    if [[ ! -f "$file" ]]; then
        curl --fail --location --proto '=https' --max-time 90 \
            "$1" -o "$file"
    fi
    echo "$2  $file" | sha256sum -c -
}
dependency https://repo.maven.apache.org/maven2/com/google/zxing/core/3.5.3/core-3.5.3.jar \
    8d8064c1636fdaef7189dd9055c7d59950a8940a12f2293956446ec3c109fd82
dependency https://repo.maven.apache.org/maven2/org/bouncycastle/bcprov-jdk18on/1.87/bcprov-jdk18on-1.87.jar \
    12d2d3dd82a9ec15e92ec7c7943ee64f6097c6dc12c07e984f1693b77565b9aa
dependency https://www.apache.org/licenses/LICENSE-2.0.txt \
    cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30 Apache-2.0.txt
qr="$cache/core-3.5.3.jar"
bc="$cache/bcprov-jdk18on-1.87.jar"
rm -rf "$out/classes" "$out/dex"
mkdir "$out/classes" "$out/dex"
javac --release 17 -cp "$platform:$qr:$bc" -d "$out/classes" ./*.java
jar cf "$out/app.jar" -C "$out/classes" .
java -cp "$tools/lib/d8.jar" com.android.tools.r8.R8 --release --min-api 33 \
    --lib "$platform" --pg-conf keep.pro --output "$out/dex" "$out/app.jar" "$qr" "$bc"
"$tools/aapt2" link -I "$platform" --manifest AndroidManifest.xml -o "$out/base.apk"
cd "$out"
unzip -p "$bc" META-INF/LICENSE.md > BouncyCastle.md
cp "$cache/Apache-2.0.txt" ZXing.txt
zip -qj base.apk dex/classes*.dex BouncyCastle.md ZXing.txt
"$tools/zipalign" -f 4 base.apk aligned.apk
key="$cache/debug.p12"
if [[ ! -f "$key" ]]; then
    keytool -genkeypair -alias debug -dname CN=Debug -storepass android \
        -keyalg RSA -keysize 2048 -validity 10000 -keystore "$key"
fi
"$tools/apksigner" sign --ks "$key" --ks-pass pass:android --out w1-upload.apk aligned.apk
"$tools/apksigner" verify --verbose w1-upload.apk
ls -lh w1-upload.apk
