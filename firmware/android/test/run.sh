#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
cache=${W1_CACHE:-"${XDG_CACHE_HOME:-$HOME/.cache}/w1-android"}
cp="../target/android/classes:$cache/core-3.5.3.jar:$cache/bcprov-jdk18on-1.87.jar"
javac --release 17 -cp "$cp" -d ../target/android/test test/Client.java
python3 -u test/phone.py java -cp "../target/android/test:$cp" dev.w1.upload.Client
