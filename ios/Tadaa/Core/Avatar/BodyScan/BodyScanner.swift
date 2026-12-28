import CoreImage
import CoreML
import CoreVideo
import Foundation
import Vision

/// F8 – photos → outlines and height → body measurements. Runs off the main actor, on this iPhone only.
actor BodyScanner {

    private let context = CIContext()
    private var loadedModel: (model: MLModel, order: [String])?

    /// Cuts the person out of the photo and measures their height.
    func process(_ photo: BodyPhoto, pose: BodyPose) throws -> BodyView {
        let upright = CIImage(cvPixelBuffer: photo.pixelBuffer).oriented(.right)
        guard let image = context.createCGImage(upright, from: upright.extent) else { throw BodyScanError.noPerson }

        let request = VNGeneratePersonSegmentationRequest()
        request.qualityLevel = .accurate
        request.outputPixelFormat = kCVPixelFormatType_OneComponent8
        try VNImageRequestHandler(cgImage: image, orientation: .up).perform([request])
        guard let mask = request.results?.first?.pixelBuffer else { throw BodyScanError.noPerson }

        let silhouette = try BodySilhouette(mask: mask, aspectRatio: Double(image.width) / Double(image.height))
        let height = try BodyHeight.estimate(photo: photo, silhouette: silhouette, pose: pose)
        return BodyView(silhouette: silhouette, height: height)
    }

    /// Front + right side and back + left side are two independent guesses; the average is steadier than either.
    func measure(_ views: [BodyPose: BodyView]) throws -> BodyScanResult {
        guard let front = views[.front], let right = views[.right], let back = views[.back], let left = views[.left] else {
            throw BodyScanError.noPerson
        }
        let heights = BodyPose.allCases.compactMap { views[$0]?.height }
        let height = heights.reduce(0, +) / Double(heights.count)

        let first = try predict(
            front: front.silhouette.modelInput(mirrored: BodyPose.front.isMirrored),
            side: right.silhouette.modelInput(mirrored: BodyPose.right.isMirrored),
            height: height
        )
        let second = try predict(
            front: back.silhouette.modelInput(mirrored: BodyPose.back.isMirrored),
            side: left.silhouette.modelInput(mirrored: BodyPose.left.isMirrored),
            height: height
        )

        var measurements: BodyMeasurements = [.height: height]
        for (name, value) in first {
            // The model also guesses weight; the avatar has no use for it, so it is dropped here.
            guard let measure = BodyMeasure(rawValue: name), let other = second[name] else { continue }
            measurements[measure] = (value + other) / 2
        }
        return BodyScanResult(
            measurements: measurements,
            heightSpread: (heights.max() ?? height) - (heights.min() ?? height),
            views: views
        )
    }

    private func predict(front: [Float], side: [Float], height: Double) throws -> [String: Double] {
        let (model, order) = try loadModel()
        let silhouettes = MLShapedArray<Float>(
            scalars: front + side, shape: [1, 2, BodySilhouette.height, BodySilhouette.width]
        )
        let input = try MLDictionaryFeatureProvider(dictionary: [
            "silhouettes": MLMultiArray(silhouettes),
            "height_cm": MLMultiArray(MLShapedArray<Float>(scalars: [Float(height)], shape: [1, 1])),
        ])
        let output = try model.prediction(from: input)
        guard let values = output.featureValue(for: "measurements")?.shapedArrayValue(of: Float.self)?.scalars,
              values.count == order.count
        else { throw BodyScanError.modelMismatch }
        return Dictionary(uniqueKeysWithValues: zip(order, values.map(Double.init)))
    }

    private func loadModel() throws -> (model: MLModel, order: [String]) {
        if let loadedModel { return loadedModel }
        let model = try ModelLoader.load("BodySilhouetteMeasurer")
        // Notebook 11 stores the order of the 14 answers inside the model.
        guard let notes = model.modelDescription.metadata[.creatorDefinedKey] as? [String: String],
              let data = notes["urutan"]?.data(using: .utf8),
              let order = try? JSONDecoder().decode([String].self, from: data)
        else { throw BodyScanError.modelMismatch }
        loadedModel = (model, order)
        return (model, order)
    }
}
