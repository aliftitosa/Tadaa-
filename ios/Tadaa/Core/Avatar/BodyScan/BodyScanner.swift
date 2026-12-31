import CoreML
import Foundation

/// F8 – camera frames → outlines → body measurements. Runs off the main actor, on this iPhone only.
actor BodyScanner {

    private var loadedModel: (model: MLModel, order: [String])?

    /// Quick look at a live photo. `nil` means the pose is good.
    func check(_ photo: BodyPhoto, pose: BodyPose) throws -> BodyHint? {
        do {
            let silhouette = try BodyOutliner.silhouette(in: photo.image, isPreview: true)
            let facing = pose.isSide ? BodyOutliner.facing(in: photo.image, bodyShare: silhouette.share) : nil
            return BodyHint.check(silhouette, facing: facing, pose: pose)
        } catch BodyScanError.hint(let hint) {
            return hint
        }
    }

    /// Precise outline of the photo that is used.
    func process(_ photo: BodyPhoto, pose: BodyPose) throws -> BodyView {
        let silhouette = try BodyOutliner.silhouette(in: photo.image, isPreview: false)
        let facing = pose.isSide ? BodyOutliner.facing(in: photo.image, bodyShare: silhouette.share) : nil
        if let hint = BodyHint.check(silhouette, facing: facing, pose: pose) { throw BodyScanError.hint(hint) }
        guard silhouette.isWhole else { throw BodyScanError.hint(.unclear) }

        // The model knows fronts, and sides that look to the right (BodyM). A flipped back is a front.
        let isMirrored = switch pose {
        case .front: false
        case .back: true
        // Trust what Vision sees; otherwise assume the user turned left, as asked.
        case .right: (facing ?? .right) == .left
        case .left: (facing ?? .left) == .left
        }
        return BodyView(silhouette: silhouette, isMirrored: isMirrored)
    }

    #if DEBUG
    func shot(from photo: BodyPhoto) -> BodyShot? {
        BodyShot(photo)
    }
    #endif

    func height(of view: BodyView, in photo: BodyPhoto, eyeDistance: Double) throws -> Double {
        try BodyHeight.estimate(photo: photo, silhouette: view.silhouette, eyeDistance: eyeDistance)
    }

    /// Skin from the close look at the face, hair from the photo that shows the whole head.
    func colors(of view: BodyView, in photo: BodyPhoto, face: FaceScan) -> BodyColors {
        let body = BodyColors(image: photo.image, headTop: Double(view.silhouette.top.y))
        let close = face.shots[.front].map { BodyColors(image: $0.image, headTop: 0) }
        return BodyColors(skin: close?.skin ?? body.skin, hair: body.hair)
    }

    /// The first and the last two photos are two independent guesses; the average is steadier than either.
    func measure(
        _ views: [BodyPose: BodyView], height: Double, colors: BodyColors?, face: FaceScan
    ) throws -> BodyScanResult {
        let first = try predict(front: views[.front], side: views[.right], height: height)
        let second = try predict(front: views[.back], side: views[.left], height: height)

        var measurements: BodyMeasurements = [.height: height]
        for (name, value) in first {
            // The model also guesses weight; the avatar has no use for it, so it is dropped here.
            guard let measure = BodyMeasure(rawValue: name), let other = second[name] else { continue }
            measurements[measure] = (value + other) / 2
        }
        let sides = [views[.right], views[.left]].compactMap { $0 }.map {
            BodyOutline(silhouette: $0.silhouette, isMirrored: $0.isMirrored)
        }
        let outline = sides.count == 2 ? sides[0].averaged(with: sides[1]) : sides.first
        return BodyScanResult(measurements: measurements, outline: outline, views: views, colors: colors, face: face)
    }

    private func predict(front: BodyView?, side: BodyView?, height: Double) throws -> [String: Double] {
        guard let front, let side else { throw BodyScanError.hint(.noPerson) }
        let (model, order) = try loadModel()
        let silhouettes = MLShapedArray<Float>(
            scalars: front.silhouette.modelInput(mirrored: front.isMirrored)
                + side.silhouette.modelInput(mirrored: side.isMirrored),
            shape: [1, 2, BodySilhouette.height, BodySilhouette.width]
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
        // Notebook 07 stores the order of the 14 answers inside the model.
        guard let notes = model.modelDescription.metadata[.creatorDefinedKey] as? [String: String],
              let data = notes["urutan"]?.data(using: .utf8),
              let order = try? JSONDecoder().decode([String].self, from: data)
        else { throw BodyScanError.modelMismatch }
        loadedModel = (model, order)
        return (model, order)
    }
}
