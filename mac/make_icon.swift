// Draws the app icon (navy tile, red "coda", cyan "SEO") as a 1024px PNG.
// Usage: swift mac/make_icon.swift out.png
import AppKit

let size: CGFloat = 1024
let out = CommandLine.arguments.count > 1 ? CommandLine.arguments[1] : "icon.png"
let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: Int(size), pixelsHigh: Int(size),
                           bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
                           colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)

let navy = NSColor(red: 5/255, green: 28/255, blue: 44/255, alpha: 1)
let red = NSColor(red: 236/255, green: 71/255, blue: 78/255, alpha: 1)
let cyan = NSColor(red: 0, green: 1, blue: 1, alpha: 1)

// macOS-style rounded tile with margin
let tile = NSRect(x: 100, y: 100, width: 824, height: 824)
navy.setFill()
NSBezierPath(roundedRect: tile, xRadius: 185, yRadius: 185).fill()

func draw(_ text: String, font: NSFont, color: NSColor, centerY: CGFloat, kern: CGFloat = 0) {
    let attrs: [NSAttributedString.Key: Any] = [.font: font, .foregroundColor: color, .kern: kern]
    let s = NSAttributedString(string: text, attributes: attrs)
    let b = s.size()
    s.draw(at: NSPoint(x: (size - b.width) / 2, y: centerY - b.height / 2))
}

draw("coda", font: NSFont(name: "Futura-Medium", size: 270) ?? .systemFont(ofSize: 270),
     color: red, centerY: 560)
red.setFill()
NSRect(x: 362, y: 405, width: 300, height: 6).fill()
draw("SEO", font: NSFont(name: "Futura-Medium", size: 150) ?? .systemFont(ofSize: 150),
     color: cyan, centerY: 315, kern: 18)

NSGraphicsContext.current = nil
try! rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: out))
