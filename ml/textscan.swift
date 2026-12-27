// Reads "sha<TAB>path" lines; prints one JSON line each: how much text the picture has and whether any of it is
// shaped like a social security number. The text itself is never written anywhere.
import Foundation
import Vision

var jobs: [(String, String)] = []
while let line = readLine() {
    let p = line.split(separator: "\t", maxSplits: 1).map(String.init)
    if p.count == 2 { jobs.append((p[0], p[1])) }
}
let ssn = try! NSRegularExpression(pattern: "\\b\\d{3}[- ]\\d{2}[- ]\\d{4}\\b")
let out = NSLock()
let gate = DispatchSemaphore(value: 6)
let group = DispatchGroup()
for (sha, path) in jobs {
    gate.wait()
    DispatchQueue.global().async(group: group) {
        autoreleasepool {
            let ask = VNRecognizeTextRequest()
            ask.recognitionLevel = .accurate
            ask.usesLanguageCorrection = false
            var line: String
            do {
                try VNImageRequestHandler(url: URL(fileURLWithPath: path)).perform([ask])
                let text = (ask.results ?? []).compactMap { $0.topCandidates(1).first?.string }.joined(separator: " ")
                let n = text.filter { $0.isLetter || $0.isNumber }.count
                let hit = ssn.firstMatch(in: text, range: NSRange(text.startIndex..., in: text)) != nil
                line = "{\"sha\":\"\(sha)\",\"chars\":\(n),\"ssn\":\(hit)}"
            } catch {
                line = "{\"sha\":\"\(sha)\",\"error\":true}"
            }
            out.lock(); print(line); fflush(stdout); out.unlock()
        }
        gate.signal()
    }
}
group.wait()
