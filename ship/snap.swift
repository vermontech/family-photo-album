// Load a page in this Mac's own WebKit, walk to a route, and write what it paints to a PNG.
// usage: snap <page.html or http address> <out.png> <width> <height> <seconds> [javascript to run after loading]
// Uses a throwaway web store and never reads or writes anybody's edits.
import Cocoa
import WebKit

let a = CommandLine.arguments
if a.count < 6 { print("usage: snap page out w h seconds [js]"); exit(2) }
let w = Double(a[3]) ?? 1600, h = Double(a[4]) ?? 1000, wait = Double(a[5]) ?? 4

final class Snap: NSObject, WKNavigationDelegate {
    let set = WKWebViewConfiguration()
    var web: WKWebView!
    var window: NSWindow?
    func go() {
        set.websiteDataStore = .nonPersistent()
        // nothing animates in a view that is not on a screen: a fade-in would stay invisible in the picture
        let still = "const s = document.createElement('style'); s.textContent = '* { animation: none !important; transition: none !important; }'; document.head.append(s);"
        set.userContentController.addUserScript(WKUserScript(source: still, injectionTime: .atDocumentEnd, forMainFrameOnly: true))
        web = WKWebView(frame: NSRect(x: 0, y: 0, width: w, height: h), configuration: set)
        web.navigationDelegate = self
        if ProcessInfo.processInfo.environment["SNAP_WINDOW"] != nil {
            window = NSWindow(contentRect: web.frame, styleMask: [.borderless], backing: .buffered, defer: false)
            window!.contentView = web
            window!.orderBack(nil)
        }
        if a[1].hasPrefix("http") { web.load(URLRequest(url: URL(string: a[1])!)); return }  // the view-only page
        web.loadFileURL(URL(fileURLWithPath: a[1]), allowingReadAccessTo: URL(fileURLWithPath: "/"))
    }
    func webView(_ v: WKWebView, didFinish n: WKNavigation!) {
        DispatchQueue.main.asyncAfter(deadline: .now() + wait / 2) { [self] in
            if a.count > 6 { v.evaluateJavaScript(a[6]) { r, e in print("js:", r ?? "-", e.map { "\($0)" } ?? "") } }
            // "load when visible" never fires without a window, so what is in view is loaded by hand here;
            // SNAP_WINDOW=1 uses a real window instead (needs a logged-in screen) and leaves the page alone
            if window == nil {
                DispatchQueue.main.asyncAfter(deadline: .now() + 1) {
                    v.evaluateJavaScript("for (const i of document.images) if (i.getBoundingClientRect().top < innerHeight) i.loading = 'eager'; 0")
                }
            }
            DispatchQueue.main.asyncAfter(deadline: .now() + wait / 2 + 1)  {
                v.takeSnapshot(with: nil) { image, error in
                    guard let t = image?.tiffRepresentation, let png = NSBitmapImageRep(data: t)?.representation(using: .png, properties: [:])
                    else { print("no picture: \(String(describing: error))"); exit(1) }
                    try! png.write(to: URL(fileURLWithPath: a[2]))
                    print("wrote \(a[2]) \(png.count) bytes")
                    exit(0)
                }
            }
        }
    }
    func webView(_ v: WKWebView, didFail n: WKNavigation!, withError e: Error) { print("failed: \(e)"); exit(1) }
    func webView(_ v: WKWebView, didFailProvisionalNavigation n: WKNavigation!, withError e: Error) { print("failed: \(e)"); exit(1) }
}
let snap = Snap()
DispatchQueue.main.async { snap.go() }
DispatchQueue.main.asyncAfter(deadline: .now() + 45) { print("gave up after 45 s"); exit(3) }
RunLoop.main.run()
