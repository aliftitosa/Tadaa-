import UIKit
import CoreML

/// Runs the on-device pipeline: face crop -> age/gender + skin type (ViT) -> acne detection (YOLO11).
/// Blocking; call it off the main actor.
nonisolated final class SkinAnalysisService: @unchecked Sendable {

    private let acneDetector: AcneDetector
    /// Optional: the ViT models are ~170 MB each and are not committed to git (see README).
    private let ageGenderModel: MLModel?
    private let skinTypeModel: MLModel?

    private static let vitInputSide = 224

    init() throws {
        acneDetector = try AcneDetector(model: try ModelLoader.load("AcneDetectionYOLO11"))
        ageGenderModel = try? ModelLoader.load("AgeGenderViT")
        skinTypeModel = try? ModelLoader.load("SkinTypeViT")
    }

    func analyze(image: UIImage) throws -> SkinAnalysisResult {
        guard let upright = ImagePreprocessor.uprightCGImage(from: image) else {
            throw SkinAnalysisError.invalidImage
        }
        guard let cropRect = try FaceCropper.faceCropRect(in: upright),
              let face = upright.cropping(to: cropRect) else {
            throw SkinAnalysisError.noFaceDetected
        }

        let ageGender = try predictAgeGender(face: face)
        let skinType = try predictSkinType(face: face)
        let acne = try acneDetector.detect(in: face).map { item in
            AcneDetectionItem(rect: Self.mapToFullImage(item.rect, crop: cropRect, imageWidth: upright.width, imageHeight: upright.height),
                              confidence: item.confidence)
        }

        return SkinAnalysisResult(
            age: ageGender?.age,
            gender: ageGender?.gender,
            skinType: skinType,
            acneDetections: acne
        )
    }

    // MARK: - ViT models

    private func predictAgeGender(face: CGImage) throws -> (age: Double, gender: String)? {
        guard let model = ageGenderModel else { return nil }
        let output = try model.prediction(from: try vitInput(face))
        guard let age = output.featureValue(for: "age")?.multiArrayValue?[0].doubleValue,
              let genderProbability = output.featureValue(for: "genderProbability")?.multiArrayValue?[0].doubleValue else {
            throw SkinAnalysisError.unexpectedModelOutput("AgeGenderViT")
        }
        // abhilash88/age-gender-prediction: sigmoid output, 1 = female.
        return (age: (age * 10).rounded() / 10, gender: genderProbability >= 0.5 ? "Female" : "Male")
    }

    private func predictSkinType(face: CGImage) throws -> String? {
        guard let model = skinTypeModel else { return nil }
        let output = try model.prediction(from: try vitInput(face))
        guard let label = output.featureValue(for: "classLabel")?.stringValue else {
            throw SkinAnalysisError.unexpectedModelOutput("SkinTypeViT")
        }
        return label.capitalized
    }

    private func vitInput(_ face: CGImage) throws -> MLFeatureProvider {
        guard let buffer = ImagePreprocessor.pixelBuffer(from: face, width: Self.vitInputSide, height: Self.vitInputSide) else {
            throw SkinAnalysisError.invalidImage
        }
        return try MLDictionaryFeatureProvider(dictionary: ["faceImage": MLFeatureValue(pixelBuffer: buffer)])
    }

    // MARK: - Coordinates

    /// Converts a rect normalized to the face crop into one normalized to the full upright photo.
    private static func mapToFullImage(_ rect: CGRect, crop: CGRect, imageWidth: Int, imageHeight: Int) -> CGRect {
        CGRect(
            x: (crop.minX + rect.minX * crop.width) / CGFloat(imageWidth),
            y: (crop.minY + rect.minY * crop.height) / CGFloat(imageHeight),
            width: rect.width * crop.width / CGFloat(imageWidth),
            height: rect.height * crop.height / CGFloat(imageHeight)
        )
    }
}
