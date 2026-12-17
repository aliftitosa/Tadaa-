import CoreImage
import CoreML

/// Runs the Core ML export of the face parsing model.
/// Contract: ml/models/face_parsing/model_card.md — input `image` [1, 3, 256, 256] RGB in [0, 1],
/// output `probs` [1, 9, 256, 256].
/// Only ever used from `FramePipeline`, one frame at a time.
nonisolated final class CoreMLFaceParser: FaceParsing, @unchecked Sendable {

    private let model: MLModel
    private let size = Int(FaceAligner.faceParsing.size)
    private let colorSpace = CGColorSpace(name: CGColorSpace.sRGB)

    /// `nil` while `FaceParsing.mlpackage` is not in the app yet.
    init?() {
        guard let model = try? ModelLoader.load("FaceParsing") else { return nil }
        self.model = model
    }

    func parse(crop: CIImage, context: CIContext) throws -> FaceParsingResult {
        let plane = size * size

        // RGBA float pixels in sRGB, row 0 = top (same as OpenCV in Python).
        var rgba = [Float](repeating: 0, count: plane * 4)
        rgba.withUnsafeMutableBytes { buffer in
            guard let base = buffer.baseAddress else { return }
            context.render(
                crop,
                toBitmap: base,
                rowBytes: size * 4 * MemoryLayout<Float>.size,
                bounds: CGRect(x: 0, y: 0, width: size, height: size),
                format: .RGBAf,
                colorSpace: colorSpace
            )
        }

        // NCHW planes: R, G, B.
        let input = try MLMultiArray(shape: [1, 3, NSNumber(value: size), NSNumber(value: size)], dataType: .float32)
        let pointer = input.dataPointer.bindMemory(to: Float.self, capacity: 3 * plane)
        for index in 0..<plane {
            pointer[index] = rgba[index * 4]
            pointer[plane + index] = rgba[index * 4 + 1]
            pointer[2 * plane + index] = rgba[index * 4 + 2]
        }

        let features = try MLDictionaryFeatureProvider(dictionary: ["image": MLFeatureValue(multiArray: input)])
        let output = try model.prediction(from: features)
        guard let probs = output.featureValue(for: "probs")?.multiArrayValue else {
            throw FaceAnalysisError.unexpectedOutput("missing output `probs`")
        }
        let scalars = MLShapedArray<Float>(converting: probs).scalars
        guard scalars.count == FaceClass.allCases.count * plane else {
            throw FaceAnalysisError.unexpectedOutput("`probs` has \(scalars.count) values")
        }
        return FaceParsingResult(size: size, probabilities: scalars)
    }
}
