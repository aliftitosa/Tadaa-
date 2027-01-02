import CoreGraphics
import CoreML
import CoreVideo
import Foundation

/// F9 – what the model thinks an item is.
nonisolated struct ItemGuess: Equatable, Sendable {
    /// Likeliest first, at most three.
    let kinds: [ItemKind]
    /// 0...1, for the first one.
    let confidence: Double
    /// Most likely something the avatar cannot wear yet: a dress, a skirt or an undershirt.
    let isUnsupported: Bool

    /// Above this 94% of the answers were right in the test of notebook 28; below it the user is asked.
    private static let enough = 0.6

    /// `nil` when it is better to ask.
    var sure: ItemKind? { !isUnsupported && confidence > Self.enough ? kinds.first : nil }

    init?(_ chances: [String: Double]) {
        let known = chances
            .compactMap { name, chance in ItemKind(rawValue: name).map { (kind: $0, chance: chance) } }
            .sorted { $0.chance > $1.chance }
        guard let first = known.first else { return nil }
        kinds = known.prefix(3).map(\.kind)
        confidence = first.chance
        isUnsupported = chances.contains { ItemKind(rawValue: $0.key) == nil && $0.value > first.chance }
    }
}

/// F9 – recognises the kind of an item, so nobody has to pick it from a list. The model is made by
/// `ml/notebooks/avatar/28_kenali_barang.ipynb`. It does not know glasses, watches and bags.
actor ItemRecognizer {

    private static let size = 224
    private let model: MLModel

    /// `nil` when the model is not in this build; then the user says what it is.
    init?() {
        guard let model = try? ModelLoader.load("ItemKindClassifier") else { return nil }
        self.model = model
    }

    /// Kind -> chance, 0...1. The names are those of `KINDS` in `ml/scripts/kinds.py`.
    func chances(in image: CGImage) -> [String: Double]? {
        guard let square = Self.square(image),
              let picture = try? MLFeatureValue(cgImage: square, pixelsWide: Self.size, pixelsHigh: Self.size, pixelFormatType: kCVPixelFormatType_32BGRA, options: nil),
              let input = try? MLDictionaryFeatureProvider(dictionary: ["gambar": picture]),
              let answer = try? model.prediction(from: input).featureValue(for: "classLabel_probs")?.dictionaryValue
        else { return nil }
        var result: [String: Double] = [:]
        for (name, chance) in answer {
            if let name = name as? String { result[name] = chance.doubleValue }
        }
        return result
    }

    /// The whole picture with grey around it, the same as `square` in `ml/scripts/kinds.py`.
    private static func square(_ image: CGImage) -> CGImage? {
        guard let space = CGColorSpace(name: CGColorSpace.sRGB),
              let context = CGContext(
                  data: nil, width: size, height: size, bitsPerComponent: 8, bytesPerRow: 0, space: space, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue
              )
        else { return nil }
        let side = CGFloat(size)
        context.setFillColor(red: 127 / 255, green: 127 / 255, blue: 127 / 255, alpha: 1)
        context.fill(CGRect(x: 0, y: 0, width: side, height: side))
        let scale = side / CGFloat(max(image.width, image.height))
        let (width, height) = (CGFloat(image.width) * scale, CGFloat(image.height) * scale)
        context.interpolationQuality = .high
        context.draw(image, in: CGRect(x: (side - width) / 2, y: (side - height) / 2, width: width, height: height))
        return context.makeImage()
    }
}
