fn main() {
    println!("cargo:rerun-if-changed=bringup.x");
    if std::env::var("TARGET").as_deref() == Ok("thumbv7em-none-eabihf") {
        let dir = std::env::var("CARGO_MANIFEST_DIR").unwrap();
        println!("cargo:rustc-link-arg-bin=w1-bringup=-T{dir}/bringup.x");
    }
}
