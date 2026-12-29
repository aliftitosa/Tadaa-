import Foundation
import RealityKit
import UIKit
import simd

/// Loads the avatar with its face, hair and clothes, and applies body shapes to all of them.
/// Add `root` to a `RealityView`.
final class AvatarRig {

    /// Things the avatar wears one of at a time.
    enum Layer {
        case top, bottom, hair
    }

    let root = Entity()

    private var skin: Entity?
    private var eyebrows: Entity?
    /// Always there: skin, eyes, eyelashes, eyebrows and innerwear.
    private var fixed: [Entity] = []
    private var innerwear: Entity?

    private var worn: [Layer: Entity] = [:]
    /// What should be worn; a file that finishes loading too late is not put on any more.
    private var wanted: [Layer: String] = [:]
    private var loaded: [String: Entity] = [:]

    private var shape = BodyShape()
    private var appearance = Appearance()

    // The textures are lighter than the real thing, so there is room for highlights. Must match `looks.py`.
    private static let skinRoom = 1.35
    private static let hairRoom = 1.8

    func load() async throws {
        guard skin == nil else { return }
        let body = try await Self.entity(named: "avatar")
        // The avatar still works without these, it only looks less alive.
        let eyes = try? await Self.entity(named: "mata")
        let lashes = try? await Self.entity(named: "bulu_mata")
        eyebrows = try? await Self.entity(named: "alis")
        innerwear = try? await Self.entity(named: Garment.innerwearFile)

        skin = body
        fixed = [body, eyes, lashes, eyebrows, innerwear].compactMap { $0 }
        if let lashes { Self.tint(lashes, with: NamedAvatarColor.hairs[0].color, isHair: true) }
        fixed.forEach { root.addChild($0) }
        applyColors()
    }

    /// Everything has the same blend shapes as the body, so it follows every change of it.
    /// `nil` takes the layer off.
    func wear(_ file: String?, as layer: Layer) async throws {
        guard let file else {
            wanted[layer] = nil
            worn.removeValue(forKey: layer)?.removeFromParent()
            return
        }
        guard wanted[layer] != file else { return }
        wanted[layer] = file

        let entity: Entity
        if let known = loaded[file] {
            entity = known
        } else {
            do {
                entity = try await Self.entity(named: file)
            } catch {
                if wanted[layer] == file { wanted[layer] = nil }
                throw error
            }
            loaded[file] = entity
        }
        guard wanted[layer] == file else { return }

        Self.apply(shape, to: entity)
        if layer == .hair { Self.tint(entity, with: appearance.hair.brightened(by: Self.hairRoom), isHair: true) }
        worn[layer]?.removeFromParent()
        worn[layer] = entity
        root.addChild(entity)
        innerwear?.isEnabled = worn[.top] == nil || worn[.bottom] == nil
    }

    func apply(_ shape: BodyShape) {
        self.shape = shape
        for entity in fixed + worn.values {
            Self.apply(shape, to: entity)
        }
    }

    /// Colours only; the hairstyle is put on with `wear`.
    func apply(_ appearance: Appearance) {
        self.appearance = appearance
        applyColors()
    }

    /// Turns the avatar around its vertical axis.
    func turn(to radians: Float) {
        root.orientation = simd_quatf(angle: radians, axis: [0, 1, 0])
    }

    // MARK: Colours

    private func applyColors() {
        if let skin { Self.tint(skin, with: appearance.skin.brightened(by: Self.skinRoom), isHair: false) }
        let hair = appearance.hair.brightened(by: Self.hairRoom)
        for entity in [eyebrows, worn[.hair]].compactMap({ $0 }) {
            Self.tint(entity, with: hair, isHair: true)
        }
    }

    private static func tint(_ entity: Entity, with color: AvatarColor, isHair: Bool) {
        for mesh in Self.meshes(in: entity) {
            guard var model = mesh.components[ModelComponent.self] else { continue }
            model.materials = model.materials.map { original -> any RealityKit.Material in
                guard var material = original as? PhysicallyBasedMaterial else { return original }
                material.baseColor.tint = UIColor(red: color.red, green: color.green, blue: color.blue, alpha: 1)
                if isHair { material.faceCulling = .none }      // strands are visible from both sides
                return material
            }
            mesh.components.set(model)
        }
    }

    // MARK: Files

    /// Loads one file and makes sure it can follow the body.
    private static func entity(named name: String) async throws -> Entity {
        let entity = try await Entity(named: name, in: .main)
        let meshes = Self.meshes(in: entity)
        for mesh in meshes where mesh.components[BlendShapeWeightsComponent.self] == nil {
            // RealityKit may already have added the component while loading; if not, build it from the mesh.
            guard let model = mesh.components[ModelComponent.self] else { continue }
            let mapping = BlendShapeWeightsMapping(meshResource: model.mesh)
            mesh.components.set(BlendShapeWeightsComponent(weightsMapping: mapping))
        }

        let expected = Set(BodyShape.axes.flatMap { [$0.down, $0.up] })
        let found = Set(meshes
            .compactMap { $0.components[BlendShapeWeightsComponent.self] }
            .flatMap { $0.weightSet.flatMap(\.weightNames) }
            .map(shortName))
        guard expected.isSubset(of: found) else {
            print("Blend shapes in \(name): \(found.sorted())")
            throw AvatarError.missingBlendShapes
        }
        return entity
    }

    private static func apply(_ shape: BodyShape, to entity: Entity) {
        let weights = shape.weights
        for mesh in Self.meshes(in: entity) {
            guard var component = mesh.components[BlendShapeWeightsComponent.self] else { continue }
            for index in component.weightSet.indices {
                // Look weights up by name: the order inside the file is not guaranteed.
                let values = component.weightSet[index].weightNames.map { weights[shortName($0)] ?? 0 }
                component.weightSet[index].weights = BlendShapeWeights(values)
            }
            mesh.components.set(component)
        }
    }

    /// Clothes have several: the cloth itself, a collar, pockets.
    private static func meshes(in entity: Entity) -> [Entity] {
        (entity.components.has(ModelComponent.self) ? [entity] : []) + entity.children.flatMap { meshes(in: $0) }
    }

    /// Names can arrive as a path ("Avatar/Badan/tinggi"); keep the last part.
    private static func shortName(_ name: String) -> String {
        name.split(separator: "/").last.map(String.init) ?? name
    }
}
