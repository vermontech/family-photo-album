// The real page with the app's real message handler, in a real window that is off the screen and silent.
// It never comes to the front, never opens Finder, and needs its own folder for the Desktop and its own edits file.
// usage: FAMILY_PHOTOS_EDITS=<scratch file> proof <Family Photos.html> <scratch desktop folder> <width> <height> <steps.json> <folder for pictures>
//   steps: [{"js": "code; the last value is printed", "wait": seconds afterwards, "shot": "name.png" (optional)}]
//   PROOF_AS=browser: no Mac app around the page. PROOF_AS=old: an app older than the page; what the page asks of it is printed.
//   PROOF_START: seconds before the first step (4; a small made-up library needs 1)
// build: swiftc proof/main.swift ../viewer/mac/bridge.swift ../viewer/mac/desktop.swift
import Cocoa
import WebKit

let a = CommandLine.arguments
guard a.count == 7, ProcessInfo.processInfo.environment["FAMILY_PHOTOS_EDITS"] != nil, !a[2].hasSuffix("/Desktop") else {
    print("needs 6 arguments, FAMILY_PHOTOS_EDITS, and a folder that is not a real Desktop"); exit(2)
}
let env = ProcessInfo.processInfo.environment, playing = env["PROOF_AS"] ?? "", start = Double(env["PROOF_START"] ?? "") ?? 4
final class OldApp: NSObject, WKScriptMessageHandler {
    func userContentController(_ c: WKUserContentController, didReceive m: WKScriptMessage) {
        print("asked:", String(data: try! JSONSerialization.data(withJSONObject: m.body, options: .sortedKeys), encoding: .utf8)!)
    }
}
struct Step: Decodable { let js: String; let wait: Double; let shot: String? }
let steps = try! JSONDecoder().decode([Step].self, from: Data(contentsOf: URL(fileURLWithPath: a[5])))

final class Proof: NSObject, WKNavigationDelegate {
    let bridge = Bridge(desk: URL(fileURLWithPath: a[2])), set = WKWebViewConfiguration()
    var web: WKWebView!, window: NSWindow!
    func go() {
        set.websiteDataStore = .nonPersistent()
        set.mediaTypesRequiringUserActionForPlayback = []
        if playing == "old" { set.userContentController.add(OldApp(), name: "familyPhotos") }
        if playing == "" { set.userContentController.add(bridge, name: "familyPhotos") }
        bridge.show = { print("show in Finder:", $0.lastPathComponent) }
        web = WKWebView(frame: NSRect(x: 0, y: 0, width: Double(a[3])!, height: Double(a[4])!), configuration: set)
        web.navigationDelegate = self
        bridge.web = web
        bridge.startFromEdits()
        if playing != "" {
            set.userContentController.removeAllUserScripts()
            set.userContentController.addUserScript(WKUserScript(source: "window.FP_EDITS = \(readEdits());", injectionTime: .atDocumentStart, forMainFrameOnly: true))
        }
        let quiet = "const make = document.createElement.bind(document); document.createElement = (t, o) => { const e = make(t, o); if (/^(video|audio)$/i.test(t)) { e.defaultMuted = true; e.muted = true; e.volume = 0; } return e; };"
        set.userContentController.addUserScript(WKUserScript(source: quiet, injectionTime: .atDocumentStart, forMainFrameOnly: true))
        window = NSWindow(contentRect: NSRect(x: -20000, y: -20000, width: web.frame.width, height: web.frame.height), styleMask: [.borderless], backing: .buffered, defer: false)
        window.contentView = web
        window.orderBack(nil)
        web.loadFileURL(URL(fileURLWithPath: a[1]), allowingReadAccessTo: URL(fileURLWithPath: "/"))
    }
    func webView(_ v: WKWebView, didFinish n: WKNavigation!) { DispatchQueue.main.asyncAfter(deadline: .now() + start) { self.next(0) } }
    func next(_ k: Int) {
        if k == steps.count { print("done"); exit(0) }
        let s = steps[k]
        web.evaluateJavaScript(s.js) { r, e in
            print("step \(k):", r ?? "-", e.map { "ERROR \($0)" } ?? "")
            DispatchQueue.main.asyncAfter(deadline: .now() + s.wait) {
                guard let shot = s.shot else { return self.next(k + 1) }
                self.web.takeSnapshot(with: nil) { image, _ in
                    if let t = image?.tiffRepresentation, let png = NSBitmapImageRep(data: t)?.representation(using: .png, properties: [:]) {
                        try! png.write(to: URL(fileURLWithPath: a[6]).appendingPathComponent(shot))
                    } else { print("no picture for \(shot)") }
                    self.next(k + 1)
                }
            }
        }
    }
}
setvbuf(stdout, nil, _IOLBF, 0)
NSApplication.shared.setActivationPolicy(.prohibited)
let proof = Proof()
DispatchQueue.main.async { proof.go() }
DispatchQueue.main.asyncAfter(deadline: .now() + 120) { print("gave up after 120 s"); exit(3) }
NSApplication.shared.run()
