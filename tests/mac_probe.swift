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
    let e = CGEvent(mouseEventSource: source, mouseType: .mouseMoved, mouseCursorPosition: p, mouseButton: .left)!
    e.flags = []  // the quit shortcuts leave Control held otherwise, and a click becomes a right click
    e.post(tap: .cghidEventTap)
}
func windows() -> [(owner: String, pid: Int, bounds: CGRect)] {
    (CGWindowListCopyWindowInfo(.optionOnScreenOnly, kCGNullWindowID) as! [[String: Any]]).map {
        (($0[kCGWindowOwnerName as String] as? String) ?? "", $0[kCGWindowOwnerPID as String] as! Int,
         CGRect(dictionaryRepresentation: $0[kCGWindowBounds as String] as! CFDictionary)!)
    }
}
/// The pointer window is the app's small one above Punch: window level 1001 (screen saver + 1).
func dot(_ pid: Int) -> CGRect? {
    (CGWindowListCopyWindowInfo(.optionOnScreenOnly, kCGNullWindowID) as! [[String: Any]])
        .first { $0[kCGWindowOwnerPID as String] as! Int == pid && $0[kCGWindowLayer as String] as! Int == 1001 }
        .map { CGRect(dictionaryRepresentation: $0[kCGWindowBounds as String] as! CFDictionary)! }
}
func key(_ code: CGKeyCode) {
    for down in [true, false] {
        let e = CGEvent(keyboardEventSource: source, virtualKey: code, keyDown: down)!
        e.flags = []
        e.post(tap: .cghidEventTap)
        usleep(80_000)
    }
}
func click(_ button: CGMouseButton) {
    let p = CGEvent(source: nil)!.location
    let types: [CGEventType] = button == .left ? [.leftMouseDown, .leftMouseUp]
        : button == .right ? [.rightMouseDown, .rightMouseUp] : [.otherMouseDown, .otherMouseUp]
    for type in types {
        let e = CGEvent(mouseEventSource: source, mouseType: type, mouseCursorPosition: p, mouseButton: button)!
        e.flags = []
        e.post(tap: .cghidEventTap)
        usleep(40_000)
    }
}

switch a[0] {
case "move":
    CGWarpMouseCursorPosition(point(a[1], a[2])); mouse(point(a[1], a[2])); usleep(200_000)
case "moveto":  // absolute
    let p = CGPoint(x: Double(a[1])!, y: Double(a[2])!)
    CGWarpMouseCursorPosition(p); mouse(p); usleep(200_000)
case "screen":  // size of the main display
case "lowpower":  // what macOS reports as Low Power Mode, the signal the app reads
    print(ProcessInfo.processInfo.isLowPowerModeEnabled ? "1" : "0")
    print("\(Int(screen.width)) \(Int(screen.height))")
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
    print("over2pt=\(errors.filter { $0 > 2 }.count) ", terminator: "")
    print(String(format: "samples=%d missing=%d median=%.2f p95=%.2f max=%.2f", errors.count, missing,
                 errors[errors.count / 2], errors[errors.count * 95 / 100], errors.last!))
case "centre":  // <png>: the orange centre of the dot against the pointer, from a screenshot without the system cursor
    let image = NSBitmapImageRep(data: FileManager.default.contents(atPath: a[1])!)!
    let scale = Double(image.pixelsWide) / screen.width, p = CGEvent(source: nil)!.location
    var sx = 0.0, sy = 0.0, n = 0.0
    for y in max(0, Int((p.y - 7) * scale))..<min(image.pixelsHigh, Int((p.y + 7) * scale)) {
        for x in max(0, Int((p.x - 7) * scale))..<min(image.pixelsWide, Int((p.x + 7) * scale)) {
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
case "orange", "dark":  // <png> <x> <y> <w> <h>: count orange (dot/toy) or dark (copied cursor) pixels in a screen-point rectangle
    let image = NSBitmapImageRep(data: FileManager.default.contents(atPath: a[1])!)!
    let scale = Double(image.pixelsWide) / screen.width
    let (x0, y0, w, h) = (Double(a[2])!, Double(a[3])!, Double(a[4])!, Double(a[5])!)
    let dark = a[0] == "dark"
    var n = 0
    for y in max(0, Int(y0 * scale))..<min(image.pixelsHigh, Int((y0 + h) * scale)) {
        for x in max(0, Int(x0 * scale))..<min(image.pixelsWide, Int((x0 + w) * scale)) {
            guard let c = image.colorAt(x: x, y: y)?.usingColorSpace(.sRGB) else { continue }
            let (r, g, b) = (c.redComponent, c.greenComponent, c.blueComponent)
            if dark {
                if r < 0.35 && g < 0.35 && b < 0.35 { n += 1 }
            } else if r > 0.65 && g > 0.15 && g < 0.62 && b < 0.35 && r - b > 0.3 && g - b > 0.05 {
                n += 1
            }
        }
    }
    print(n)
case "watch":  // <pid> <seconds>: every few ms, is the system cursor showing, is the dot there
    let pid = Int(a[1])!
    var samples = 0, two = 0, none = 0
    var twoSince: Date?, noneSince: Date?, worstTwo = 0.0, worstNone = 0.0
    let start = Date()
    while -start.timeIntervalSinceNow < Double(a[2])! {
        let v = visible() != 0, d = dot(pid) != nil
        samples += 1
        if v && d { two += 1; if twoSince == nil { twoSince = Date() } } else { twoSince = nil }
        if !v && !d { none += 1; if noneSince == nil { noneSince = Date() } } else { noneSince = nil }
        if let t = twoSince { worstTwo = max(worstTwo, -t.timeIntervalSinceNow * 1000) }
        if let t = noneSince { worstNone = max(worstNone, -t.timeIntervalSinceNow * 1000) }
        usleep(4_000)
    }
    print(String(format: "samples=%d both_showing=%d longest_both=%.0fms neither_showing=%d longest_neither=%.0fms",
                 samples, two, worstTwo, none, worstNone))
    exit(worstTwo <= 50 && worstNone <= 100 ? 0 : 1)
case "shapes":  // <x> <y> <seconds>: which cursor macOS reports while the mouse stirs by one point there
    _ = NSApplication.shared
    func same(_ a: NSCursor, _ b: NSCursor) -> Bool {
        abs(a.image.size.width - b.image.size.width) < 0.6 && abs(a.image.size.height - b.image.size.height) < 0.6
            && abs(a.hotSpot.x - b.hotSpot.x) < 0.6 && abs(a.hotSpot.y - b.hotSpot.y) < 0.6
    }
    var count = ["arrow": 0, "ibeam": 0, "other": 0, "unknown": 0], n = 0, changes = 0, last = ""
    let start = Date()
    while -start.timeIntervalSinceNow < Double(a[3])! {
        if n % 3 == 0 { mouse(CGPoint(x: Double(a[1])! + Double(n / 3 % 2), y: Double(a[2])!)) }
        usleep(10_000)
        var kind = "unknown"
        if let c = NSCursor.currentSystem { kind = same(c, .arrow) ? "arrow" : same(c, .iBeam) ? "ibeam" : "other" }
        count[kind]! += 1; n += 1
        if !last.isEmpty && kind != last { changes += 1 }
        last = kind
    }
    print(["ibeam", "arrow", "other", "unknown"].map { "\($0)=\(count[$0]! * 100 / n)%" }.joined(separator: " ") + " changes=\(changes) samples=\(n)")
case "flags":
    print(CGEventSource.flagsState(.hidSystemState).intersection([.maskControl, .maskShift, .maskCommand, .maskAlternate]).rawValue)
case "click":  // left | right | middle, where the pointer is
    click(a[1] == "left" ? .left : a[1] == "right" ? .right : .center)
case "key":
    key(CGKeyCode(a[1])!)
case "scroll":  // <lines>: six wheel events that way
    for _ in 0..<6 {
        CGEvent(scrollWheelEvent2Source: source, units: .line, wheelCount: 1, wheel1: Int32(a[1])!, wheel2: 0, wheel3: 0)!.post(tap: .cghidEventTap)
        usleep(100_000)
    }
case "menu":  // <pid> <row y> <png>: open the menu bar item, picture it, click the row
    guard let item = windows().first(where: { $0.pid == Int(a[1])! && $0.bounds.minY == 0 && $0.bounds.height < 50 }) else { exit(1) }
    let p = CGPoint(x: item.bounds.midX, y: item.bounds.midY)
    CGWarpMouseCursorPosition(p); mouse(p); usleep(300_000); click(.left); sleep(1)
    let shot = Process(); shot.executableURL = URL(fileURLWithPath: "/usr/sbin/screencapture"); shot.arguments = ["-x", a[3]]
    try! shot.run(); shot.waitUntilExit()
    let row = CGPoint(x: item.bounds.midX, y: Double(a[2])!)
    mouse(row); usleep(400_000); click(.left)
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
