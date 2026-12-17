import Foundation

nonisolated enum SkinAnalysisError: LocalizedError {
    case invalidImage
    case noFaceDetected
    case modelMissing(String)
    case unexpectedModelOutput(String)

    var errorDescription: String? {
        switch self {
        case .invalidImage:
            return "The photo could not be processed. Please try another one."
        case .noFaceDetected:
            return "No face was found. Make sure your whole face is visible and well lit."
        case .modelMissing(let name):
            return "The \(name) model is not bundled with this build."
        case .unexpectedModelOutput(let name):
            return "The \(name) model returned an unexpected output."
        }
    }
}
