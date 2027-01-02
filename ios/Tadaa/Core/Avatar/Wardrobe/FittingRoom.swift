import CoreGraphics
import Foundation
import ImageIO
import TadaaCloth

/// F8, F9 – puts scanned clothes on the user's real avatar: photo -> sizes -> pattern -> sewn -> falls on the body. The work is
/// done by the package `TadaaCloth`, away from the main actor.
nonisolated enum FittingRoom {

    /// `items` from the inside out. Stops soon after its task is cancelled.
    @concurrent
    static func dress(_ items: [ScannedItem], on body: FittingBody, skin: DrawnSkin, progress: @escaping @Sendable (Double) -> Void) async throws -> WornOutfit {
        let clothes = try items.map { item in
            do {
                return try cloth(from: item)
            } catch let problem as GarmentPhotoError {
                throw FittingError(problem, name: item.name)
            }
        }
        return try Dressing.wear(clothes, on: body.wearer, skin: skin, body: body.sizes, memory: FallenClothes(items, on: body), progress: progress)
    }

    private static func cloth(from item: ScannedItem) throws -> Cloth {
        guard let tailoring = item.kind.tailoring, let scale = item.scale else { throw FittingError.unreadable }
        let folder = ItemStore.folder(of: item)
        func photo(_ file: String, _ mask: String) throws -> GarmentPhoto? {
            guard let picture = image(folder.appending(path: file)), let garment = image(folder.appending(path: mask)) else { return nil }
            let (width, height) = (picture.width, picture.height)
            guard let pixels = bytes(of: picture, width, height, isGrey: false), let isGarment = bytes(of: garment, width, height, isGrey: true) else { return nil }
            return try GarmentPhoto(pixels: pixels, isGarment: isGarment.map { $0 > 127 }, width: width, height: height, scale: scale, isTop: item.kind.slot != .bottom)
        }
        guard let front = try photo(ItemFile.front, ItemFile.frontMask) else { throw FittingError.unreadable }
        // A back that cannot be read is no reason to refuse the item; then the front is used there too.
        let back = try? photo(ItemFile.back, ItemFile.backMask)
        return Cloth(cut: tailoring.cut, fabric: tailoring.fabric, front: front, back: back, sizes: item.sizes, light: light(item.white))
    }

    /// Ordinary paper returns 86% of the light. Whatever the camera saw instead was the lamp.
    private static func light(_ white: [Double]?) -> SIMD3<Float> {
        guard let white, white.count == 3 else { return SIMD3(1, 1, 1) }
        let gain = white.map { value -> Float in
            let v = value / 255
            let linear = v <= 0.04045 ? v / 12.92 : pow((v + 0.055) / 1.055, 2.4)
            return Float(0.86 / max(linear, 0.02))
        }
        return SIMD3(gain[0], gain[1], gain[2])
    }

    private static func image(_ file: URL) -> CGImage? {
        guard let source = CGImageSourceCreateWithURL(file as CFURL, nil) else { return nil }
        return CGImageSourceCreateImageAtIndex(source, 0, nil)
    }

    /// The first row is the top.
    private static func bytes(of image: CGImage, _ width: Int, _ height: Int, isGrey: Bool) -> [UInt8]? {
        let channels = isGrey ? 1 : 4
        guard let space = isGrey ? CGColorSpaceCreateDeviceGray() : CGColorSpace(name: CGColorSpace.sRGB) else { return nil }
        let info = isGrey ? CGImageAlphaInfo.none.rawValue : CGImageAlphaInfo.noneSkipLast.rawValue
        var pixels = [UInt8](repeating: 0, count: width * height * channels)
        let isDrawn = pixels.withUnsafeMutableBytes { buffer -> Bool in
            guard let context = CGContext(
                data: buffer.baseAddress, width: width, height: height, bitsPerComponent: 8, bytesPerRow: width * channels, space: space, bitmapInfo: info
            ) else { return false }
            context.draw(image, in: CGRect(x: 0, y: 0, width: width, height: height))
            return true
        }
        return isDrawn ? pixels : nil
    }
}

nonisolated enum FittingError: Error {
    case sleevesTooClose(String)
    case legsTooClose(String)
    case cornersNotFound(String)
    case unreadable

    init(_ problem: GarmentPhotoError, name: String) {
        switch problem {
        case .sleevesTooClose: self = .sleevesTooClose(name)
        case .legsTooClose: self = .legsTooClose(name)
        case .unreadable: self = .cornersNotFound(name)
        }
    }

    var message: String {
        switch self {
        case .sleevesTooClose(let name): "Lengan \(name) nempel ke badan bajunya di foto. Renggangin sedikit, lalu scan lagi."
        case .legsTooClose(let name): "Kedua kaki \(name) nempel di foto. Renggangin sedikit, lalu scan lagi."
        case .cornersNotFound(let name): "Sudut jahitan \(name) nggak ketemu. Coba scan lagi, digelar lurus di lantai polos."
        case .unreadable: "Fotonya nggak kebuka. Coba scan lagi barangnya."
        }
    }
}
