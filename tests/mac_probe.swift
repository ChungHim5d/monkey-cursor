// Small helper for tests/mac_app_test.sh (CI runner only): pointer, window bounds,
// screenshot comparison and the quit shortcut.
import AppKit

let a = Array(CommandLine.arguments.dropFirst())
let screen = CGDisplayBounds(CGMainDisplayID())
switch a[0] {
case "move":  // offset from the centre of the main display
    CGWarpMouseCursorPosition(CGPoint(x: screen.midX + Double(a[1])!, y: screen.midY + Double(a[2])!))
case "windows":
    print("display \(screen)")
    for w in CGWindowListCopyWindowInfo(.optionOnScreenOnly, kCGNullWindowID) as! [[String: Any]]
    where "\(w[kCGWindowOwnerPID as String]!)" == a[1] {
        print("window layer=\(w[kCGWindowLayer as String]!) bounds=\(w[kCGWindowBounds as String]!)".replacingOccurrences(of: "\n", with: ""))
    }
case "diff":  // before.png after.png: how much changed, ignoring the menu bar
    func load(_ p: String) -> NSBitmapImageRep { NSBitmapImageRep(data: FileManager.default.contents(atPath: p)!)! }
    let b = load(a[1]), c = load(a[2])
    let scale = Double(b.pixelsWide) / screen.width
    var total = 0, changed = 0, near = 0
    for y in stride(from: Int(40 * scale), to: min(b.pixelsHigh, c.pixelsHigh), by: 2) {
        for x in stride(from: 0, to: min(b.pixelsWide, c.pixelsWide), by: 2) {
            var p = [Int](repeating: 0, count: 5), q = p
            b.getPixel(&p, atX: x, y: y); c.getPixel(&q, atX: x, y: y)
            total += 1
            if abs(p[0] - q[0]) + abs(p[1] - q[1]) + abs(p[2] - q[2]) > 24 {
                changed += 1
                if abs(Double(x) / scale - screen.width / 2) < 200 && abs(Double(y) / scale - screen.height / 2) < 200 { near += 1 }
            }
        }
    }
    let share = Double(changed) / Double(total)
    print("changed=\(String(format: "%.4f", share)) near_pointer_samples=\(near)")
    exit(share < 0.08 && near > 200 ? 0 : 1)
case "hotkey":  // Control+Option+Shift+M
    for down in [true, false] {
        let e = CGEvent(keyboardEventSource: CGEventSource(stateID: .hidSystemState), virtualKey: 0x2E, keyDown: down)!
        e.flags = [.maskControl, .maskAlternate, .maskShift]
        e.post(tap: .cghidEventTap)
        usleep(100_000)
    }
default: exit(2)
}
