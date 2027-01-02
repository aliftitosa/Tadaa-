import Foundation
import RealityKit
import TadaaCloth

/// F2, F8 – the user's real avatar: own face, skin, hair and body, made by `ml/notebooks/avatar/27_avatar_to_iphone.ipynb`.
/// It stays on this iPhone. The clothes are made here, by `FittingRoom`.
final class TwinAvatar {

    let root: Entity
    /// `nil` for a file from before the app could dress the avatar; that one wears what is in the file.
    let body: FittingBody?

    private let clothes = Entity()
    private let skin: [SkinPart]

    private nonisolated static let folder = URL.applicationSupportDirectory.appending(path: "Avatar", directoryHint: .isDirectory)
    private nonisolated static let model = folder.appending(path: "avatar.usdz")
    private nonisolated static let archive = folder.appending(path: "avatar.tadaa")

    nonisolated static var isSaved: Bool { FileManager.default.fileExists(atPath: model.path(percentEncoded: false)) }

    init() async throws {
        let figure = try await Entity(contentsOf: Self.model)
        root = figure
        body = try await Self.readBody()
        skin = ["Kepala", "Badan"].flatMap { name in
            figure.findEntity(named: name).map { SkinPart.all(in: $0) } ?? []
        }
        Self.finish(root)
        clothes.position.y = body?.sole ?? 0
        root.addChild(clothes)
        let studio = try await AvatarStudio.environment()
        root.components.set(ImageBasedLightComponent(source: .single(studio), intensityExponent: 1.1))
        root.components.set(ImageBasedLightReceiverComponent(imageBasedLight: root))
    }

    // MARK: Clothes

    /// The skin that is drawn, as `FittingRoom` needs it.
    var drawnSkin: DrawnSkin {
        var (positions, triangles) = ([SIMD3<Float>](), [UInt32]())
        for part in skin {
            let first = UInt32(positions.count)
            positions += part.positions(relativeTo: root, sole: body?.sole ?? 0)
            triangles += part.triangles.map { $0 + first }
        }
        return DrawnSkin(positions: positions, triangles: triangles)
    }

    /// Everything is made first and then changed at once, so nobody sees half an outfit.
    func wear(_ outfit: WornOutfit) async throws {
        var garments: [ModelEntity] = []
        for layer in outfit.layers { garments.append(try await ClothModel.make(layer)) }
        var (meshes, first) = ([MeshResource](), 0)
        for part in skin {
            let count = part.triangles.count / 3
            meshes.append(try await part.mesh(showing: outfit.visibleSkin[first..<first + count]))
            first += count
        }
        try Task.checkCancellation()
        for old in Array(clothes.children) { old.removeFromParent() }
        for garment in garments { clothes.addChild(garment) }
        for (part, mesh) in zip(skin, meshes) { part.show(mesh) }
    }

    // MARK: The file

    /// Keeps the file the user picked, and returns the items that came along. An older avatar is replaced only once the new
    /// one is complete.
    @concurrent
    static func save(from picked: URL) async throws -> [String: Data] {
        let isScoped = picked.startAccessingSecurityScopedResource()
        defer { if isScoped { picked.stopAccessingSecurityScopedResource() } }
        let data = try Data(contentsOf: picked, options: .mappedIfSafe)
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        if data.prefix(2) == Data("PK".utf8) {                      // a bare .usdz, from before the app could dress it
            try data.write(to: model, options: [.atomic, .completeFileProtection])
            try? FileManager.default.removeItem(at: archive)
            return [:]
        }
        let content = try Archive(data)
        _ = try FittingBody(content, stamp: "")
        try content.data("avatar.usdz").write(to: model, options: [.atomic, .completeFileProtection])
        try data.write(to: archive, options: [.atomic, .completeFileProtection])
        var items: [String: Data] = [:]
        for name in content.names where name.hasPrefix("barang/") { items[name] = try content.data(name) }
        return items
    }

    nonisolated static func remove() throws {
        try FileManager.default.removeItem(at: folder)
    }

    @concurrent
    private static func readBody() async throws -> FittingBody? {
        let path = archive.path(percentEncoded: false)
        guard FileManager.default.fileExists(atPath: path) else { return nil }
        let date = try FileManager.default.attributesOfItem(atPath: path)[.modificationDate] as? Date ?? .distantPast
        return try FittingBody(Archive(Data(contentsOf: archive, options: .mappedIfSafe)), stamp: "\(Int(date.timeIntervalSince1970))")
    }

    // MARK: What a USDZ file cannot say

    /// The names come from `ml/scripts/phone.py`.
    private static func finish(_ entity: Entity, name: String = "") {
        let name = entity.name.isEmpty ? name : entity.name
        if var model = entity.components[ModelComponent.self] {
            model.materials = model.materials.map { original -> any RealityKit.Material in
                guard var material = original as? PhysicallyBasedMaterial else { return original }
                if name.hasPrefix("Rambut") {
                    material.faceCulling = .none
                    material.specular = 0.25                // thin ribbons glitter when each one shines by itself
                } else if name.hasPrefix("BuluMata") {
                    material.faceCulling = .none
                } else if name.hasPrefix("Mata") {
                    material.clearcoat = 1.0                // the wet film over the eye
                    material.clearcoatRoughness = 0.02
                } else if name == "Kepala" || name == "Badan" {
                    material.specular = 0.35                // light goes into skin; what comes straight back looks like oil
                } else if name.hasPrefix("Kain") {
                    material.faceCulling = .none
                    material.specular = 0.2
                }
                return material
            }
            entity.components.set(model)
        }
        for child in entity.children { finish(child, name: name) }
    }
}
