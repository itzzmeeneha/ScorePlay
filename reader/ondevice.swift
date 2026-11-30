// Talks to the language model built into macOS 26. Runs on this Mac only; nothing is sent anywhere.
// "status" prints whether it can be used. Otherwise it reads {"system","prompt"} as JSON and prints the answer.
import Foundation
import FoundationModels

@main struct Main {
    static func main() async {
        let model = SystemLanguageModel.default
        if CommandLine.arguments.contains("status") {
            switch model.availability {
            case .available: print("ready")
            case .unavailable(.appleIntelligenceNotEnabled): print("off")
            case .unavailable(.modelNotReady): print("downloading")
            case .unavailable: print("unsupported")
            }
            return
        }
        let data = FileHandle.standardInput.readDataToEndOfFile()
        guard let o = try? JSONSerialization.jsonObject(with: data) as? [String: String] else { exit(2) }
        let session = LanguageModelSession(instructions: o["system"] ?? "")
        do {
            let r = try await session.respond(to: o["prompt"] ?? "", options: GenerationOptions(temperature: 0.2, maximumResponseTokens: 350))
            print(r.content)
        } catch {
            FileHandle.standardError.write("\(error)".data(using: .utf8)!)
            exit(1)
        }
    }
}
