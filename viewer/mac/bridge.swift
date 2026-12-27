// What the page may ask of the Mac: keep the answers, put a copy on the Desktop, show a file in Finder.
import Cocoa
import WebKit

let store: URL = {
    if let given = ProcessInfo.processInfo.environment["FAMILY_PHOTOS_EDITS"] { return URL(fileURLWithPath: given) }
    return FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0].appendingPathComponent("Family Photos/edits.json")
}()

/// Atomic write; the version before it stays beside it as edits.before.json.
func saveEdits(_ text: String) throws {
    guard let data = text.data(using: .utf8), (try JSONSerialization.jsonObject(with: data)) is [String: Any] else { return }
    try FileManager.default.createDirectory(at: store.deletingLastPathComponent(), withIntermediateDirectories: true)
    if let old = try? Data(contentsOf: store) {
        try old.write(to: store.deletingLastPathComponent().appendingPathComponent("edits.before.json"), options: .atomic)
    }
    try data.write(to: store, options: .atomic)
}

func readEdits() -> String {
    for name in ["edits.json", "edits.before.json"] {
        let place = name == "edits.json" ? store : store.deletingLastPathComponent().appendingPathComponent(name)
        if let data = try? Data(contentsOf: place), (try? JSONSerialization.jsonObject(with: data)) is [String: Any],
           let text = String(data: data, encoding: .utf8) { return text }
    }
    return "{}"
}

final class Bridge: NSObject, WKScriptMessageHandler {
    weak var web: WKWebView?
    let desk: URL
    var show: (URL) -> Void = { NSWorkspace.shared.activateFileViewerSelecting([$0]) }  // a proof must not open Finder on the screen
    private let copying = DispatchQueue(label: "desktop")  // one at a time: a long copy never stops the window

    init(desk: URL) { self.desk = desk }

    /// The page reads the edits as it starts; "<" is escaped so no name can end the script.
    /// FP_APP tells it what this app can do: a page can be newer than the app around it until it is closed and opened again.
    func startFromEdits() {
        let edits = readEdits().replacingOccurrences(of: "<", with: "\\u003c")
        guard let scripts = web?.configuration.userContentController else { return }
        scripts.removeAllUserScripts()
        scripts.addUserScript(WKUserScript(source: "window.FP_APP = {desktop: true}; window.FP_EDITS = \(edits);", injectionTime: .atDocumentStart, forMainFrameOnly: true))
    }

    private func call(_ what: String, _ with: Any) {
        let data = try! JSONSerialization.data(withJSONObject: with, options: .fragmentsAllowed)
        web?.evaluateJavaScript("FP.\(what)(\(String(data: data, encoding: .utf8)!))")
    }
    func tell(_ words: String) { call("tell", words) }

    func userContentController(_ c: WKUserContentController, didReceive message: WKScriptMessage) {
        guard message.frameInfo.request.url?.isFileURL == true, let what = message.body as? [String: Any] else { return }
        switch what["do"] as? String {
        case "save":
            do {
                try saveEdits(what["edits"] as? String ?? "")
                startFromEdits()  // a reload must start from what was just done, not from what was there at launch
            } catch { tell("That did not work: \(error.localizedDescription)") }
        case "reveal":
            let found = (what["paths"] as? [String] ?? []).first { FileManager.default.fileExists(atPath: $0) }
            if let found { show(URL(fileURLWithPath: found)) } else { tell("That file is not on this computer yet.") }
        case "desktop":
            copying.async { [desk] in
                let answer = saveToDesktop(what, desk: desk)
                DispatchQueue.main.async { self.call("saved", answer) }
            }
        default: break
        }
    }
}
