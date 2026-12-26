fn main() {
    // index.html and bridge.js are embedded at compile time; rebuild whenever either changes.
    println!("cargo:rerun-if-changed=../../index.html");
    println!("cargo:rerun-if-changed=src/bridge.js");
    tauri_build::build()
}
