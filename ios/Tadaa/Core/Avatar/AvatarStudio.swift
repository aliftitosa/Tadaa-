import CoreGraphics
import RealityKit

/// The light of a photo studio for the real avatar: a large soft lamp on the left, a weak one on the right, one from behind.
/// Same idea as `ml/scripts/studio.py`, so the phone and the notebooks look alike.
enum AvatarStudio {

    static func lights() -> Entity {
        let studio = Entity()
        let key = DirectionalLight()
        key.light.intensity = 2000
        key.shadow = DirectionalLightComponent.Shadow(maximumDistance: 6, depthBias: 3)
        key.look(at: [0, 1.2, 0], from: [-1.6, 2.7, 2.6], relativeTo: nil)
        let rim = DirectionalLight()
        rim.light.intensity = 900
        rim.look(at: [0, 1.4, 0], from: [1.2, 2.4, -2.4], relativeTo: nil)
        studio.addChild(key)
        studio.addChild(rim)
        return studio
    }

    /// What is reflected in the skin, the hair and the eyes: a grey room with white panels.
    static func environment() async throws -> EnvironmentResource {
        let size = CGSize(width: 1024, height: 512)
        guard let space = CGColorSpace(name: CGColorSpace.sRGB),
              let context = CGContext(
                  data: nil, width: Int(size.width), height: Int(size.height), bitsPerComponent: 8, bytesPerRow: 0, space: space,
                  bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue
              )
        else { throw AvatarError.missingStudio }
        context.setFillColor(gray: 0.42, alpha: 1)
        context.fill(CGRect(origin: .zero, size: size))
        context.setFillColor(gray: 0.22, alpha: 1)                  // the floor
        context.fill(CGRect(x: 0, y: 0, width: size.width, height: size.height * 0.40))
        context.setFillColor(gray: 1, alpha: 1)
        for panel in 0..<4 {
            context.fill(CGRect(x: size.width * (CGFloat(panel) / 4 + 0.06), y: size.height * 0.58, width: size.width * 0.12, height: size.height * 0.24))
        }
        guard let image = context.makeImage() else { throw AvatarError.missingStudio }
        return try await EnvironmentResource(equirectangular: image, withName: "studio")
    }
}
