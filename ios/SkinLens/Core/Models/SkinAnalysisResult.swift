import Foundation
import CoreGraphics

/// One acne spot found by the detector.
nonisolated struct AcneDetectionItem: Identifiable, Equatable, Sendable {
    let id = UUID()
    /// Bounding box normalized to the upright captured photo (origin top-left, 0...1).
    let rect: CGRect
    let confidence: Float
}

/// Severity derived from the lesion count, following the Hayashi criteria used to grade ACNE04
/// (the dataset the detector was trained on). This is a count heuristic, not a clinical diagnosis.
nonisolated enum AcneSeverity: String, Sendable {
    case clear = "Clear"
    case mild = "Mild"
    case moderate = "Moderate"
    case severe = "Severe"

    init(count: Int) {
        switch count {
        case 0: self = .clear
        case 1...5: self = .mild
        case 6...20: self = .moderate
        default: self = .severe
        }
    }
}

nonisolated struct SkinAnalysisResult: Sendable {
    /// `nil` when the corresponding model is not bundled (see README, "Core ML models").
    var age: Double?
    var gender: String?
    var skinType: String?
    var acneDetections: [AcneDetectionItem]

    var acneCount: Int { acneDetections.count }
    var acneSeverity: AcneSeverity { AcneSeverity(count: acneCount) }
}
