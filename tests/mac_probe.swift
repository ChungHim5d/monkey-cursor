// Helper for tests/mac_app_test.sh (CI runner only): synthetic mouse and keys, cursor and
// window state, and measurements of the red dot.
import AppKit

let a = Array(CommandLine.arguments.dropFirst())
let screen = CGDisplayBounds(CGMainDisplayID())
let source = CGEventSource(stateID: .hidSystemState)
typealias Visible = @convention(c) () -> Int32
let visible = unsafeBitCast(dlsym(UnsafeMutableRawPointer(bitPattern: -2), "CGCursorIsVisible")!, to: Visible.self)

func point(_ x: String, _ y: String) -> CGPoint { CGPoint(x: screen.midX + Double(x)!, y: screen.midY + Double(y)!) }
func mouse(_ p: CGPoint) {
    CGEvent(mouseEventSource: source, mouseType: .mouseMoved, mouseCursorPosition: p, mouseButton: .left)!.post(tap: .cghidEventTap)
}
func windows() -> [(owner: String, pid: Int, bounds: CGRect)] {
    (CGWindowListCopyWindowInfo(.optionOnScreenOnly, kCGNullWindowID) as! [[String: Any]]).map {
        (($0[kCGWindowOwnerName as String] as? String) ?? "", $0[kCGWindowOwnerPID as String] as! Int,
         CGRect(dictionaryRepresentation: $0[kCGWindowBounds as String] as! CFDictionary)!)
    }
}
/// The pointer window is the app's small one (the menu bar item is at the very top).
func dot(_ pid: Int) -> CGRect? {
    windows().first { $0.pid == pid && $0.bounds.width <= 64 && $0.bounds.height <= 64 && $0.bounds.minY > 0 }?.bounds
}

switch a[0] {
case "move":
    CGWarpMouseCursorPosition(point(a[1], a[2])); mouse(point(a[1], a[2])); usleep(200_000)
case "moveto":  // absolute
    let p = CGPoint(x: Double(a[1])!, y: Double(a[2])!)
    CGWarpMouseCursorPosition(p); mouse(p); usleep(200_000)
case "wiggle":
    for i in 0..<Int(Double(a[1])! * 60) {
        let t = Double(i) / 30
        mouse(CGPoint(x: screen.midX + 220 * cos(t), y: screen.midY + 120 * sin(t))); usleep(16_000)
    }
case "state":  // <pid>
    print("visible=\(visible() != 0 ? 1 : 0) dot=\(dot(Int(a[1])!) != nil ? 1 : 0)")
case "punch":  // <pid>: Punch's window belongs at pointer + beside (36,10) - (254,226)
    let p = CGEvent(source: nil)!.location
    guard let w = windows().first(where: { $0.pid == Int(a[1])! && $0.bounds.width == 640 }) else { print("no window"); exit(1) }
    let off = hypot(w.bounds.minX - (p.x - 218), w.bounds.minY - (p.y - 216))
    print(String(format: "window_off=%.2f points", off))
    exit(off <= 2 ? 0 : 1)
case "window":  // <owner name>: bounds of its biggest window
    if let w = windows().filter({ $0.owner == a[1] }).max(by: { $0.bounds.width * $0.bounds.height < $1.bounds.width * $1.bounds.height }) {
        print("\(Int(w.bounds.minX)) \(Int(w.bounds.minY)) \(Int(w.bounds.width)) \(Int(w.bounds.height))")
    }
case "track":  // <pid> <seconds> <speed in points/s>: distance from the dot window's centre to the pointer
    let pid = Int(a[1])!, speed = Double(a[3])!
    var errors: [Double] = [], missing = 0
    let start = Date()
    while -start.timeIntervalSinceNow < Double(a[2])! {
        let t = -start.timeIntervalSinceNow * speed / 180
        let p = CGPoint(x: screen.midX + 180 * cos(t), y: screen.midY + 180 * sin(t))
        mouse(p); usleep(25_000)  // more than one refresh at 60 Hz
        if let d = dot(pid) { errors.append(hypot(d.midX - p.x, d.midY - p.y)) } else { missing += 1 }
    }
    errors.sort()
    if errors.isEmpty { print("samples=0 missing=\(missing)"); exit(1) }
    print(String(format: "samples=%d missing=%d median=%.2f p95=%.2f max=%.2f", errors.count, missing,
                 errors[errors.count / 2], errors[errors.count * 95 / 100], errors.last!))
case "centre":  // <png>: the orange centre of the dot against the pointer, from a screenshot without the system cursor
    let image = NSBitmapImageRep(data: FileManager.default.contents(atPath: a[1])!)!
    let scale = Double(image.pixelsWide) / screen.width, p = CGEvent(source: nil)!.location
    var sx = 0.0, sy = 0.0, n = 0.0
    for y in Int((p.y - 7) * scale)..<Int((p.y + 7) * scale) {
        for x in Int((p.x - 7) * scale)..<Int((p.x + 7) * scale) {
            guard let c = image.colorAt(x: x, y: y)?.usingColorSpace(.sRGB) else { continue }
            if c.redComponent > 0.6 && c.greenComponent > 0.2 && c.greenComponent < 0.5 && c.blueComponent < 0.25 {
                sx += Double(x) + 0.5; sy += Double(y) + 0.5; n += 1
            }
        }
    }
    if n == 0 { print("no dot found at the pointer"); exit(1) }
    let off = hypot(sx / n / scale - p.x, sy / n / scale - p.y)
    print(String(format: "orange_pixels=%.0f centre_off=%.2f points", n, off))
    exit(off <= 1.5 ? 0 : 1)
case "watch":  // <pid> <seconds>: ten times a second, is the system cursor showing, is the dot there
    let pid = Int(a[1])!
    var samples = 0, two = 0, none = 0, run = 0, worst = 0
    let start = Date()
    while -start.timeIntervalSinceNow < Double(a[2])! {
        let v = visible() != 0, d = dot(pid) != nil
        samples += 1
        if v && d { two += 1; run += 1 } else { run = 0 }
        if !v && !d { none += 1 }
        worst = max(worst, run)
        usleep(100_000)
    }
    print("samples=\(samples) both_showing=\(two) longest_both=\(worst) neither_showing=\(none)")
    exit(none == 0 && worst <= 2 ? 0 : 1)
case "crop":  // <png> <out png>: 120x80 points round the pointer, four times larger
    let image = NSBitmapImageRep(data: FileManager.default.contents(atPath: a[1])!)!.cgImage!
    let scale = Double(image.width) / screen.width, p = CGEvent(source: nil)!.location
    let cut = image.cropping(to: CGRect(x: (p.x - 40) * scale, y: (p.y - 30) * scale, width: 120 * scale, height: 80 * scale))!
    let big = CGContext(data: nil, width: 480, height: 320, bitsPerComponent: 8, bytesPerRow: 0,
                        space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
    big.interpolationQuality = .none
    big.draw(cut, in: CGRect(x: 0, y: 0, width: 480, height: 320))
    try! NSBitmapImageRep(cgImage: big.makeImage()!).representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: a[2]))
case "hotkey":  // Control+Shift+M with Option or Command
    for down in [true, false] {
        let e = CGEvent(keyboardEventSource: source, virtualKey: 0x2E, keyDown: down)!
        e.flags = [.maskControl, .maskShift, a[1] == "command" ? .maskCommand : .maskAlternate]
        e.post(tap: .cghidEventTap)
        usleep(100_000)
    }
default: exit(2)
}
