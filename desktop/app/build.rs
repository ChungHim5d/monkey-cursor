fn main() {
    // index.html and bridge.js are embedded at compile time; rebuild whenever either changes.
    println!("cargo:rerun-if-changed=../../index.html");
    println!("cargo:rerun-if-changed=src/mac.js");
    println!("cargo:rerun-if-changed=src/bridge.js");
    println!("cargo:rerun-if-changed=src/settings.html");
    println!("cargo:rerun-if-changed=src/punch_variants.js");
    println!("cargo:rerun-if-changed=src/pan_james.js");
    println!("cargo:rerun-if-changed=src/spider_monkey.js");
    tauri_build::build()
}
