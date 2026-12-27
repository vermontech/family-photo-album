// Family Photos: a window around "Family Photos.html". It keeps names and favorites in a file, copies a
// picture to the Desktop and shows a file in Finder. It opens no network connection and changes no photo.
import Cocoa
import WebKit

let title = "Family Photos"
let files = FileManager.default

/// Where the photo folder may be: beside the app, the shared folder, or a plugged-in drive.
func findPage() -> URL? {
    var places = [Bundle.main.bundleURL.deletingLastPathComponent(), URL(fileURLWithPath: "/Users/Shared/Family Photos")]
    let drives = (try? files.contentsOfDirectory(at: URL(fileURLWithPath: "/Volumes"), includingPropertiesForKeys: nil)) ?? []
    places += drives.map { $0.appendingPathComponent("Family Photos") }
    if let given = ProcessInfo.processInfo.environment["FAMILY_PHOTOS"] { places.insert(URL(fileURLWithPath: given), at: 0) }
    return places.map { $0.appendingPathComponent("Family Photos.html") }.first { files.fileExists(atPath: $0.path) }
}

final class App: NSObject, NSApplicationDelegate, WKNavigationDelegate, WKUIDelegate {
    var window: NSWindow!
    var web: WKWebView!
    let bridge = Bridge(desk: FileManager.default.urls(for: .desktopDirectory, in: .userDomainMask)[0])

    func applicationDidFinishLaunching(_ note: Notification) {
        NSApp.mainMenu = menu()
        let set = WKWebViewConfiguration()
        set.userContentController.add(bridge, name: "familyPhotos")
        set.mediaTypesRequiringUserActionForPlayback = []
        set.preferences.isElementFullscreenEnabled = true
        web = WKWebView(frame: .zero, configuration: set)
        bridge.web = web
        web.navigationDelegate = self
        web.uiDelegate = self
        web.allowsMagnification = false
        web.underPageBackgroundColor = NSColor(red: 0.086, green: 0.125, blue: 0.165, alpha: 1)
        let screen = NSScreen.main?.visibleFrame ?? NSRect(x: 0, y: 0, width: 1600, height: 1000)
        window = NSWindow(contentRect: screen, styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        window.title = title
        window.appearance = NSAppearance(named: .darkAqua)
        window.backgroundColor = web.underPageBackgroundColor
        window.titlebarAppearsTransparent = true
        window.collectionBehavior = .fullScreenPrimary
        window.minSize = NSSize(width: 900, height: 600)
        window.isReleasedWhenClosed = false
        window.contentView = web
        window.setFrame(screen, display: true)
        window.setFrameAutosaveName("main")
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        open()
    }

    func open() {
        guard let page = findPage() else {
            web.loadHTMLString("""
                <body style="background:#16202a;color:#f4f6f3;font:26px Avenir Next;padding:18vh 12vw">
                <h1 style="font:400 52px Superclarendon">Your photos are not here yet</h1>
                <p>If they are on the photo drive, plug it in, then choose Reload from the View menu.</p></body>
                """, baseURL: nil)
            return
        }
        bridge.startFromEdits()
        web.loadFileURL(page, allowingReadAccessTo: URL(fileURLWithPath: "/"))
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ app: NSApplication) -> Bool { true }
    func applicationSupportsSecureRestorableState(_ app: NSApplication) -> Bool { true }

    // only pages on this computer open here
    func webView(_ w: WKWebView, decidePolicyFor action: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        let url = action.request.url
        decisionHandler(url?.isFileURL == true || url?.scheme == "about" ? .allow : .cancel)
    }
    func webViewWebContentProcessDidTerminate(_ w: WKWebView) { open() }

    @objc func reload() { open() }
    @objc func goBack() { web.goBack() }
    @objc func goForward() { web.goForward() }

    func menu() -> NSMenu {
        let bar = NSMenu()
        func add(_ name: String, _ items: [NSMenuItem]) {
            let top = NSMenuItem(), sub = NSMenu(title: name)
            items.forEach(sub.addItem)
            top.submenu = sub
            bar.addItem(top)
        }
        func item(_ t: String, _ a: Selector, _ k: String, mask: NSEvent.ModifierFlags = .command) -> NSMenuItem {
            let i = NSMenuItem(title: t, action: a, keyEquivalent: k)
            i.keyEquivalentModifierMask = mask
            return i
        }
        add(title, [item("Hide \(title)", #selector(NSApplication.hide(_:)), "h"), .separator(), item("Quit \(title)", #selector(NSApplication.terminate(_:)), "q")])
        add("Edit", [item("Undo", Selector(("undo:")), "z"), .separator(), item("Cut", #selector(NSText.cut(_:)), "x"), item("Copy", #selector(NSText.copy(_:)), "c"),
                     item("Paste", #selector(NSText.paste(_:)), "v"), item("Select All", #selector(NSText.selectAll(_:)), "a")])
        add("View", [item("Back", #selector(goBack), "["), item("Forward", #selector(goForward), "]"), item("Reload", #selector(reload), "r"), .separator(),
                     item("Enter Full Screen", #selector(NSWindow.toggleFullScreen(_:)), "f", mask: [.command, .control])])
        add("Window", [item("Close", #selector(NSWindow.performClose(_:)), "w"), item("Minimize", #selector(NSWindow.performMiniaturize(_:)), "m")])
        return bar
    }
}

let app = NSApplication.shared
let delegate = App()
app.setActivationPolicy(.regular)
app.delegate = delegate
app.run()
