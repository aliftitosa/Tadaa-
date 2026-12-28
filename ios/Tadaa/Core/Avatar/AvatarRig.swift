import Foundation
import RealityKit
import simd

/// Loads the avatar and its clothes, and applies body shapes to all of them. Add `root` to a `RealityView`.
final class AvatarRig {

    let root = Entity()

    private var body: Entity?
    private var innerwear: Entity?
    private var worn: [Garment.Slot: Entity] = [:]
    /// What should be worn; a garment that finishes loading too late is not put on any more.
    private var wanted: [Garment.Slot: String] = [:]
    private var loaded: [String: Entity] = [:]
    private var shape = BodyShape()

    func load() async throws {
        guard body == nil else { return }
        let avatar = try await Self.entity(named: "avatar")
        innerwear = try? await Self.entity(named: Garment.innerwearFile)
        body = avatar
        root.addChild(avatar)
        if let innerwear { root.addChild(innerwear) }
    }

    /// Clothes have the same blend shapes as the body, so they follow every change of it.
    func wear(_ garment: Garment) async throws {
        guard wanted[garment.slot] != garment.id else { return }
        wanted[garment.slot] = garment.id

        let entity: Entity
        if let known = loaded[garment.id] {
            entity = known
        } else {
            do {
                entity = try await Self.entity(named: garment.id)
            } catch {
                if wanted[garment.slot] == garment.id { wanted[garment.slot] = nil }
                throw error
            }
            loaded[garment.id] = entity
        }
        guard wanted[garment.slot] == garment.id else { return }

        Self.apply(shape, to: entity)
        worn[garment.slot]?.removeFromParent()
        worn[garment.slot] = entity
        root.addChild(entity)
        innerwear?.isEnabled = worn.count < 2
    }

    func apply(_ shape: BodyShape) {
        self.shape = shape
        for entity in [body, innerwear].compactMap({ $0 }) + worn.values {
            Self.apply(shape, to: entity)
        }
    }

    /// Turns the avatar around its vertical axis.
    func turn(to radians: Float) {
        root.orientation = simd_quatf(angle: radians, axis: [0, 1, 0])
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
