// "Save to Desktop": copies videos under a readable name. The files in the library are only read.
import AVFoundation
import Foundation

/// True when a double-click in Finder will play it here. A Windows video, or a video saved under a picture's name, will not.
func opensHere(_ file: URL) -> Bool {
    let asset = AVURLAsset(url: file), pictures = asset.tracks(withMediaType: .video)
    return asset.isPlayable && !pictures.isEmpty && pictures.allSatisfy { $0.isDecodable }
}

/// The untouched original when this Mac can play it, else the app's own full-quality copy, else the original as it is.
func bestFile(originals: [URL], ready: URL?) -> URL? {
    let here = FileManager.default.fileExists(atPath:)
    let original = originals.first { here($0.path) }, copy = ready.flatMap { here($0.path) ? $0 : nil }
    if let original, copy == nil || opensHere(original) { return original }
    return copy
}

func safeName(_ given: String) -> String {
    let name = given.components(separatedBy: CharacterSet(charactersIn: "/:\\").union(.controlCharacters)).joined(separator: "-")
        .trimmingCharacters(in: CharacterSet(charactersIn: ". -"))
    return name.isEmpty ? "Family video" : String(name.prefix(120))
}

/// Puts a finished file or folder into `place`. A name in use gets " 2", " 3": nothing is ever replaced.
func settle(_ made: URL, in place: URL, name: String, ext: String) throws -> URL {
    for n in 1...9999 {
        let to = place.appendingPathComponent(name + (n > 1 ? " \(n)" : "") + (ext.isEmpty ? "" : ".\(ext)"))
        if FileManager.default.fileExists(atPath: to.path) { continue }
        do {
            try FileManager.default.moveItem(at: made, to: to)
            return to
        } catch CocoaError.fileWriteFileExists { continue }
    }
    throw CocoaError(.fileWriteFileExists)
}

/// message: {"items": [{"name", "paths": [originals], "ready": the copy that plays}], "folder": name, when they go into one folder}
/// answer: {"saved", "missing", "name", "path"} and "trouble", in plain words, when something went wrong
func saveToDesktop(_ message: [String: Any], desk: URL) -> [String: Any] {
    let files = FileManager.default
    let items = message["items"] as? [[String: Any]] ?? []
    var saved = 0, missing = 0, last: URL?
    func answer(_ trouble: String? = nil) -> [String: Any] {
        var out: [String: Any] = ["saved": saved, "missing": missing, "name": last?.lastPathComponent ?? "", "path": last?.path ?? ""]
        if let trouble { out["trouble"] = trouble }
        return out
    }
    do {
        // copied beside the Desktop first, so a half-finished video never shows on it
        let work = try files.url(for: .itemReplacementDirectory, in: .userDomainMask, appropriateFor: desk, create: true)
        defer { try? files.removeItem(at: work) }
        let folder = (message["folder"] as? String).map(safeName), into = work.appendingPathComponent("folder")
        if folder != nil { try files.createDirectory(at: into, withIntermediateDirectories: true) }
        var done = 0
        for item in items {
            let ready = (item["ready"] as? String).flatMap { $0.isEmpty ? nil : URL(fileURLWithPath: $0) }
            guard let from = bestFile(originals: (item["paths"] as? [String] ?? []).map { URL(fileURLWithPath: $0) }, ready: ready) else { missing += 1; continue }
            let copy = work.appendingPathComponent("copy")
            try? files.removeItem(at: copy)
            try files.copyItem(at: from, to: copy)
            last = try settle(copy, in: folder == nil ? desk : into, name: safeName(item["name"] as? String ?? ""), ext: from.pathExtension.lowercased())
            done += 1
            if folder == nil { saved = done }
        }
        if let folder, done > 0 {
            last = try settle(into, in: desk, name: folder, ext: "")
            saved = done
        }
        return answer()
    } catch let e as CocoaError where e.code == .fileWriteNoPermission || e.code == .fileReadNoPermission {
        last = nil
        return answer("This Mac did not let Family Photos put it on the Desktop. In System Settings, open Privacy & Security, then Files and Folders, and switch on Desktop for Family Photos.")
    } catch let e as CocoaError where e.code == .fileWriteOutOfSpace {
        last = nil
        return answer("This Mac is too full to save that to the Desktop.")
    } catch {
        last = nil
        return answer("That could not be saved to the Desktop: \(error.localizedDescription)")
    }
}
