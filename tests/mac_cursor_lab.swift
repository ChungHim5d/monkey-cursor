// Temporary: a bare background program that does what mac_pointer.rs does, one ingredient at a
// time, to find which one turns the I-beam into the arrow and what shows a hidden cursor.
//   lab <seconds> [window] [resize] [order] [pulse] [reset] [once]
import AppKit

let a = Array(CommandLine.arguments.dropFirst()), on = { (s: String) in a.contains(s) }
let rtld = UnsafeMutableRawPointer(bitPattern: -2)
_ = dlopen("/System/Library/PrivateFrameworks/SkyLight.framework/SkyLight", RTLD_LAZY)
typealias Conn = @convention(c) () -> UInt32
typealias SetProp = @convention(c) (UInt32, UInt32, CFString, CFBoolean) -> Int32
typealias Visible = @convention(c) () -> Int32
let conn = unsafeBitCast(dlsym(rtld, "_CGSDefaultConnection")!, to: Conn.self)
let setProp = unsafeBitCast(dlsym(rtld, "CGSSetConnectionProperty")!, to: SetProp.self)
let visible = unsafeBitCast(dlsym(rtld, "CGCursorIsVisible")!, to: Visible.self)
func background(_ yes: Bool) { _ = setProp(conn(), conn(), "SetsCursorInBackground" as CFString, yes ? kCFBooleanTrue : kCFBooleanFalse) }
var hides = 0, count = 0, failed = 0, row = 0, worst = 0
func hide() {
    if !on("once") || hides == 0 { background(true) }  // the app itself sets it only once
    if on("reset") { while count > 0 { CGDisplayShowCursor(CGMainDisplayID()); count -= 1 } }
    CGDisplayHideCursor(CGMainDisplayID()); hides += 1; count += 1
    if visible() != 0 { failed += 1; row += 1; worst = max(worst, row) } else { row = 0 }
    if on("pulse") { background(false) }
}

let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let side = on("resize") ? 32.0 : 128.0
let w = NSWindow(contentRect: NSRect(x: 0, y: 0, width: side, height: side), styleMask: .borderless, backing: .buffered, defer: false)
w.isOpaque = false; w.backgroundColor = .clear; w.hasShadow = false; w.ignoresMouseEvents = true
w.level = NSWindow.Level(rawValue: 1001)
w.disableCursorRects()
w.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary, .ignoresCycle]
let view = NSImageView(frame: NSRect(x: 0, y: 0, width: side, height: side))
view.image = NSCursor.arrow.image
w.contentView = view
hide()
if on("window") { w.orderFrontRegardless() }
var ticks = 0, wasArrow = true
let timer = Timer(timeInterval: 1 / 60, repeats: true) { _ in
    ticks += 1
    if visible() != 0 { hide() }
    let m = NSEvent.mouseLocation
    let arrow = NSCursor.currentSystem.map { abs($0.image.size.width - NSCursor.arrow.image.size.width) < 0.6 } ?? true
    if on("resize") && arrow != wasArrow { w.setContentSize(arrow ? NSSize(width: 32, height: 32) : NSSize(width: 9, height: 18)) }
    wasArrow = arrow
    w.setFrameOrigin(NSPoint(x: m.x - w.frame.width / 2, y: m.y - w.frame.height / 2))
    if on("order") && ticks % 60 == 0 { w.orderFrontRegardless() }
    if Double(ticks) > Double(a[0])! * 60 { print("hides=\(hides) still_visible_after_hide=\(failed) most_in_a_row=\(worst)"); exit(0) }
}
RunLoop.main.add(timer, forMode: .common)
app.run()
