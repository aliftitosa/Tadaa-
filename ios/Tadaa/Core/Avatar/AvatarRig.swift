import Foundation
import RealityKit
import simd

/// Loads the avatar and applies body shapes to it. Add `root` to a `RealityView`.
final class AvatarRig {

    let root = Entity()
    private var body: Entity?

    func load() async throws {
        guard body == nil else { return }
        let avatar = try await Entity(named: "avatar", in: .main)
        guard let mesh = Self.firstEntityWithMesh(in: avatar) else { throw AvatarError.missingBlendShapes }

        // RealityKit may already have added the component while loading; if not, build it from the mesh.
        if mesh.components[BlendShapeWeightsComponent.self] == nil, let model = mesh.components[ModelComponent.self] {
            let mapping = BlendShapeWeightsMapping(meshResource: model.mesh)
            mesh.components.set(BlendShapeWeightsComponent(weightsMapping: mapping))
        }

        let expected = Set(BodyShape.axes.flatMap { [$0.down, $0.up] })
        let found = Set((mesh.components[BlendShapeWeightsComponent.self]?.weightSet ?? BlendShapeWeightsSet())
            .flatMap(\.weightNames)
            .map(Self.shortName))
        guard expected.isSubset(of: found) else {
            print("Avatar blend shapes found: \(found.sorted())")
            throw AvatarError.missingBlendShapes
        }

        body = mesh
        root.addChild(avatar)
    }

    func apply(_ shape: BodyShape) {
        guard let body, var component = body.components[BlendShapeWeightsComponent.self] else { return }
        let weights = shape.weights
        for index in component.weightSet.indices {
            // Look weights up by name: the order inside the file is not guaranteed.
            let values = component.weightSet[index].weightNames.map { weights[Self.shortName($0)] ?? 0 }
            component.weightSet[index].weights = BlendShapeWeights(values)
        }
        body.components.set(component)
    }

    /// Turns the avatar around its vertical axis.
    func turn(to radians: Float) {
        root.orientation = simd_quatf(angle: radians, axis: [0, 1, 0])
    }

    private static func firstEntityWithMesh(in entity: Entity) -> Entity? {
        if entity.components.has(ModelComponent.self) { return entity }
        for child in entity.children {
            if let match = firstEntityWithMesh(in: child) { return match }
        }
        return nil
    }

    /// Names can arrive as a path ("Avatar/Badan/tinggi"); keep the last part.
    private static func shortName(_ name: String) -> String {
        name.split(separator: "/").last.map(String.init) ?? name
    }
}
