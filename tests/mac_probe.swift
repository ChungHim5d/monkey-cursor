// Helper for tests/mac_app_test.sh (CI runner only): synthetic mouse and keys, window
// bounds and screenshot comparison.
import AppKit

let a = Array(CommandLine.arguments.dropFirst())
let screen = CGDisplayBounds(CGMainDisplayID())
let source = CGEventSource(stateID: .hidSystemState)
func at(_ dx: Double, _ dy: Double) -> CGPoint { CGPoint(x: screen.midX + dx, y: screen.midY + dy) }
func mouse(_ type: CGEventType, _ p: CGPoint) {
    CGEvent(mouseEventSource: source, mouseType: type, mouseCursorPosition: p, mouseButton: .left)!.post(tap: .cghidEventTap)
}
/// Moves in a circle for `seconds`, 60 times a second.
func circle(_ seconds: Double, _ type: CGEventType) {
    for i in 0..<Int(seconds * 60) {
        let t = Double(i) / 60 * 2
        mouse(type, at(220 * cos(t), 120 * sin(t)))
        usleep(16_000)
    }
}
switch a[0] {
case "move":  // offset from the centre of the main display
    CGWarpMouseCursorPosition(at(Double(a[1])!, Double(a[2])!))
    mouse(.mouseMoved, at(Double(a[1])!, Double(a[2])!))
    usleep(200_000)  // an event posted just before exit can be lost
case "wiggle":
    circle(Double(a[1])!, .mouseMoved)
case "drag":  // left button held while moving, then held still long enough for a screenshot
    mouse(.leftMouseDown, at(220, 0))
    circle(Double(a[1])!, .leftMouseDragged)
    mouse(.leftMouseUp, at(220, 0))
case "scroll":  // a trackpad-like stream of pixel scroll events
    for _ in 0..<Int(Double(a[1])! * 60) {
        CGEvent(scrollWheelEvent2Source: source, units: .pixel, wheelCount: 1, wheel1: Int32(a[2])!, wheel2: 0, wheel3: 0)!.post(tap: .cghidEventTap)
        usleep(16_000)
    }
case "windows":  // checks the overlay sits where Punch belongs beside the pointer: offset (dx, dy)
    let want = at(Double(a[2])!, Double(a[3])!)  // window = pointer + beside (36,10) - (254,226)
    var found = false
    // what the app reads; differs from `want` if the synthetic jump did not take
    print("pointer reported=\(CGEvent(source: nil)!.location) wanted=\(want)")
    for w in CGWindowListCopyWindowInfo(.optionOnScreenOnly, kCGNullWindowID) as! [[String: Any]]
    where "\(w[kCGWindowOwnerPID as String]!)" == a[1] {
        let b = CGRect(dictionaryRepresentation: w[kCGWindowBounds as String] as! CFDictionary)!
        print("window \(b) wanted origin=(\(want.x - 218), \(want.y - 216))")
        if b.width == 640 && b.height == 560 && abs(b.minX - (want.x - 218)) < 6 && abs(b.minY - (want.y - 216)) < 6 { found = true }
    }
    exit(found ? 0 : 1)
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
case "hotkey":  // Control+Shift+M with Option or Command
    for down in [true, false] {
        let e = CGEvent(keyboardEventSource: source, virtualKey: 0x2E, keyDown: down)!
        e.flags = [.maskControl, .maskShift, a[1] == "command" ? .maskCommand : .maskAlternate]
        e.post(tap: .cghidEventTap)
        usleep(100_000)
    }
default: exit(2)
}
