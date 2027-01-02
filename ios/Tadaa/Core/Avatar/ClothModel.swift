import CoreGraphics
import Foundation
import RealityKit
import TadaaCloth

/// F8 – one garment as RealityKit draws it: the cloth that fell on the avatar, with the user's own photo as fabric.
enum ClothModel {

    static func make(_ layer: WornOutfit.Layer) async throws -> ModelEntity {
        var shape = MeshDescriptor(name: "Kain")
        shape.positions = MeshBuffer(layer.surface.positions)
        shape.normals = MeshBuffer(layer.surface.normals)
        shape.textureCoordinates = MeshBuffer(layer.surface.places)
        shape.primitives = .triangles(layer.surface.triangles)

        let texture = try await TextureResource(image: picture(layer.print), withName: nil, options: .init(semantic: .color))
        var material = PhysicallyBasedMaterial()
        material.baseColor = .init(texture: .init(texture))
        material.roughness = 0.88
        material.metallic = 0.0
        material.specular = 0.2                                     // fabric shines far less than skin
        material.faceCulling = .none
        return ModelEntity(mesh: try await MeshResource(from: [shape]), materials: [material])
    }

    private static func picture(_ print: Print) throws -> CGImage {
        guard let space = CGColorSpace(name: CGColorSpace.sRGB), let data = CGDataProvider(data: Data(print.pixels) as CFData),
              let image = CGImage(
                  width: print.width, height: print.height, bitsPerComponent: 8, bitsPerPixel: 32, bytesPerRow: print.width * 4, space: space,
                  bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.noneSkipLast.rawValue), provider: data, decode: nil,
                  shouldInterpolate: true, intent: .defaultIntent
              )
        else { throw FittingError.unreadable }
        return image
    }
}
