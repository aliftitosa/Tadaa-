import CoreML
import CoreGraphics

/// Runs the YOLO11 acne detector (exported from Ultralytics without built-in NMS)
/// and decodes its raw output into boxes.
nonisolated final class AcneDetector: @unchecked Sendable {

    struct Configuration: Sendable {
        /// Minimum class score to keep a box. 0.25 is the F1 peak on the validation split
        /// (`ml/results/acne-yolo11n/BoxF1_curve.png`).
        var confidenceThreshold: Float = 0.25
        var iouThreshold: Float = 0.45
        var maxDetections = 100
    }

    private let model: MLModel
    private let configuration: Configuration
    private let inputName: String
    private let outputName: String
    private let inputSide: Int

    init(model: MLModel, configuration: Configuration = Configuration()) throws {
        let description = model.modelDescription
        guard let input = description.inputDescriptionsByName.first(where: { $0.value.type == .image }),
              let output = description.outputDescriptionsByName.first(where: { $0.value.type == .multiArray }),
              let side = input.value.imageConstraint?.pixelsWide else {
            throw SkinAnalysisError.unexpectedModelOutput("AcneDetectionYOLO11")
        }
        self.model = model
        self.configuration = configuration
        self.inputName = input.key
        self.outputName = output.key
        self.inputSide = side
    }

    /// Returns detections normalized to `cgImage` (top-left origin).
    func detect(in cgImage: CGImage) throws -> [AcneDetectionItem] {
        guard let letterboxed = ImagePreprocessor.letterboxedPixelBuffer(from: cgImage, side: inputSide) else {
            throw SkinAnalysisError.invalidImage
        }
        let (buffer, transform) = letterboxed

        let input = try MLDictionaryFeatureProvider(dictionary: [inputName: MLFeatureValue(pixelBuffer: buffer)])
        let output = try model.prediction(from: input)
        guard let multiArray = output.featureValue(for: outputName)?.multiArrayValue else {
            throw SkinAnalysisError.unexpectedModelOutput("AcneDetectionYOLO11")
        }

        let candidates = try decode(multiArray)
        return nonMaximumSuppression(candidates)
            .prefix(configuration.maxDetections)
            .map { candidate in
                AcneDetectionItem(
                    rect: transform.normalizedSourceRect(fromModelRect: candidate.rect),
                    confidence: candidate.confidence
                )
            }
            .filter { !$0.rect.isEmpty }
    }

    // MARK: - Decoding

    private struct Candidate {
        let rect: CGRect // model-input pixels
        let confidence: Float
    }

    /// Output layout is [1, 4 + classes, anchors]: rows 0-3 are cx, cy, w, h in input pixels,
    /// the remaining rows are per-class scores (already sigmoid-activated).
    private func decode(_ multiArray: MLMultiArray) throws -> [Candidate] {
        let shape = multiArray.shape.map(\.intValue)
        guard shape.count == 3, shape[1] >= 5 else {
            throw SkinAnalysisError.unexpectedModelOutput("AcneDetectionYOLO11")
        }
        let channels = shape[1]
        let anchors = shape[2]
        let values = MLShapedArray<Float>(converting: multiArray).scalars

        var candidates: [Candidate] = []
        for anchor in 0..<anchors {
            var score: Float = 0
            for channel in 4..<channels {
                score = max(score, values[channel * anchors + anchor])
            }
            guard score >= configuration.confidenceThreshold else { continue }

            let cx = CGFloat(values[anchor])
            let cy = CGFloat(values[anchors + anchor])
            let w = CGFloat(values[2 * anchors + anchor])
            let h = CGFloat(values[3 * anchors + anchor])
            candidates.append(Candidate(rect: CGRect(x: cx - w / 2, y: cy - h / 2, width: w, height: h),
                                        confidence: score))
        }
        return candidates
    }

    private func nonMaximumSuppression(_ candidates: [Candidate]) -> [Candidate] {
        var kept: [Candidate] = []
        for candidate in candidates.sorted(by: { $0.confidence > $1.confidence }) {
            let overlaps = kept.contains { iou($0.rect, candidate.rect) > CGFloat(configuration.iouThreshold) }
            if !overlaps { kept.append(candidate) }
        }
        return kept
    }

    private func iou(_ a: CGRect, _ b: CGRect) -> CGFloat {
        let intersection = a.intersection(b)
        guard !intersection.isNull else { return 0 }
        let intersectionArea = intersection.width * intersection.height
        let unionArea = a.width * a.height + b.width * b.height - intersectionArea
        return unionArea > 0 ? intersectionArea / unionArea : 0
    }
}
