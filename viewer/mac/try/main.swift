// The Desktop half of the app without a window, for the tests: a message in, the answer out, both JSON.
// usage: try <folder that stands in for the Desktop> <message>
import Foundation
let message = try! JSONSerialization.jsonObject(with: Data(CommandLine.arguments[2].utf8)) as! [String: Any]
let answer = saveToDesktop(message, desk: URL(fileURLWithPath: CommandLine.arguments[1]))
print(String(data: try! JSONSerialization.data(withJSONObject: answer), encoding: .utf8)!)
