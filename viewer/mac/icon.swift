// Draws the app icon: a stack of prints, the front one a sunrise over water. swift icon.swift <out.png>
import Cocoa
let S = 1024.0
let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: 1024, pixelsHigh: 1024, bitsPerSample: 8, samplesPerPixel: 4,
                           hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
func c(_ h: Int) -> NSColor { NSColor(red: Double(h >> 16) / 255, green: Double(h >> 8 & 255) / 255, blue: Double(h & 255) / 255, alpha: 1) }
let tile = NSBezierPath(roundedRect: NSRect(x: 100, y: 100, width: 824, height: 824), xRadius: 186, yRadius: 186)
NSGradient(starting: c(0x2b3d4d), ending: c(0x16202a))!.draw(in: tile, angle: -90)
func card(_ deg: Double, _ dx: Double, _ paint: (NSRect) -> Void) {
    NSGraphicsContext.saveGraphicsState()
    let t = NSAffineTransform()
    t.translateX(by: S / 2 + dx, yBy: S / 2)
    t.rotate(byDegrees: deg)
    t.concat()
    let shadow = NSShadow()
    shadow.shadowColor = NSColor(white: 0, alpha: 0.45)
    shadow.shadowBlurRadius = 30
    shadow.shadowOffset = NSSize(width: 0, height: -10)
    shadow.set()
    c(0xf4f6f3).setFill()
    NSBezierPath(roundedRect: NSRect(x: -285, y: -235, width: 570, height: 470), xRadius: 14, yRadius: 14).fill()
    NSShadow().set()
    paint(NSRect(x: -250, y: -200, width: 500, height: 400))
    NSGraphicsContext.restoreGraphicsState()
}
card(11, 22) { c(0x6f8fa3).setFill(); $0.fill() }
card(-9, -18) { c(0xa9b8c2).setFill(); $0.fill() }
card(1.5, 0) { r in
    NSGraphicsContext.current!.saveGraphicsState()
    NSBezierPath(rect: r).addClip()
    NSGradient(colors: [c(0xf08a5d), c(0xffc53d), c(0xffe6a3)])!.draw(in: r, angle: 90)
    c(0xfffaf0).setFill()
    NSBezierPath(ovalIn: NSRect(x: -72, y: -72, width: 144, height: 144)).fill()
    c(0x2f5d73).setFill()
    let hill = NSBezierPath()
    hill.move(to: NSPoint(x: -250, y: -20))
    hill.curve(to: NSPoint(x: 60, y: -70), controlPoint1: NSPoint(x: -160, y: 70), controlPoint2: NSPoint(x: -60, y: 20))
    hill.line(to: NSPoint(x: -250, y: -70))
    hill.fill()
    c(0x3f7f95).setFill()
    NSRect(x: -250, y: -200, width: 500, height: 134).fill()
    c(0xffe6a3).setFill()
    for (k, w) in [150.0, 104, 62].enumerated() { NSBezierPath(roundedRect: NSRect(x: -w / 2, y: -98 - Double(k) * 34, width: w, height: 9), xRadius: 4, yRadius: 4).fill() }
    NSGraphicsContext.current!.restoreGraphicsState()
}
try! rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: CommandLine.arguments[1]))
