import Foundation

nonisolated enum BodyScanError: Error {
    case hint(BodyHint)
    case implausibleHeight
    case modelMismatch

    /// Shown and read out loud.
    var message: String {
        switch self {
        case .hint(let hint): hint.message
        case .implausibleHeight: "Tinggimu belum kebaca. Coba geser HP-nya sedikit."
        case .modelMismatch: "Modelnya belum bisa dibuka."
        }
    }
}
