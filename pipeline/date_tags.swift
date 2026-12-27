// usage: tags <originals folder> <list: id TAB path>. Reads headers only. id, taken, digitized, changed, make, model, software, dpi, bytes
import Foundation
import ImageIO
let base = CommandLine.arguments[1], rows = try! String(contentsOfFile: CommandLine.arguments[2], encoding: .utf8).split(separator: "\n")
var out = [String](repeating: "", count: rows.count); let lock = NSLock()
DispatchQueue.concurrentPerform(iterations: rows.count) { n in autoreleasepool {
  let p = rows[n].split(separator: "\t", maxSplits: 1).map(String.init)
  var f = [String](repeating: "", count: 7)
  if let s = CGImageSourceCreateWithURL(URL(fileURLWithPath: base + "/" + p[1]) as CFURL, nil), let d = CGImageSourceCopyPropertiesAtIndex(s, 0, nil) as? [String: Any] {
    let e = d["{Exif}"] as? [String: Any] ?? [:], t = d["{TIFF}"] as? [String: Any] ?? [:]
    f = [e["DateTimeOriginal"], e["DateTimeDigitized"], t["DateTime"], t["Make"], t["Model"], t["Software"], d["DPIWidth"]].map { "\($0 ?? "")".replacingOccurrences(of: "\t", with: " ").replacingOccurrences(of: "\n", with: " ") }
  } else { f[0] = "UNREADABLE" }
  let line = p[0] + "\t" + f.joined(separator: "\t"); lock.lock(); out[n] = line; lock.unlock()
} }
print(out.joined(separator: "\n"))
