import RealityKit
import simd

/// One mesh of the avatar's skin. Skin under clothes is not drawn: it costs time, and it could come through the fabric.
struct SkinPart {

    private let entity: Entity
    /// The whole skin; it is never thrown away, because the next outfit may show more of it.
    private let contents: MeshResource.Contents
    let triangles: [UInt32]

    /// `entity` or what is below it.
    static func all(in entity: Entity) -> [SkinPart] {
        let mine = entity.components[ModelComponent.self].map { [SkinPart(entity, $0.mesh.contents)] } ?? []
        return mine + entity.children.flatMap { all(in: $0) }
    }

    private init(_ entity: Entity, _ contents: MeshResource.Contents) {
        (self.entity, self.contents) = (entity, contents)
        var (all, first) = ([UInt32](), UInt32(0))
        for model in contents.models {
            for part in model.parts {
                all += (part.triangleIndices?.elements ?? []).map { $0 + first }
                first += UInt32(part.positions.count)
            }
        }
        triangles = all
    }

    /// Metres above the soles of the feet.
    func positions(relativeTo root: Entity, sole: Float) -> [SIMD3<Float>] {
        let place = entity.transformMatrix(relativeTo: root)
        return contents.models.flatMap { model in
            model.parts.flatMap { part in
                part.positions.elements.map { point in
                    let p = place * SIMD4(point, 1)
                    return SIMD3(p.x, p.y - sole, p.z)
                }
            }
        }
    }

    /// `isVisible`: one value per triangle, in the order of `triangles`.
    func mesh(showing isVisible: ArraySlice<Bool>) async throws -> MeshResource {
        var (changed, next) = (MeshResource.Contents(), isVisible.startIndex)
        changed.instances = contents.instances
        changed.skeletons = contents.skeletons
        changed.models = MeshModelCollection(contents.models.map { model in
            MeshResource.Model(id: model.id, parts: model.parts.map { part in
                var (part, kept) = (part, [UInt32]())
                let old = part.triangleIndices?.elements ?? []
                for k in stride(from: 0, to: old.count - 2, by: 3) {
                    if isVisible[next] { kept += old[k..<k + 3] }
                    next += 1
                }
                if kept.isEmpty { kept = [0, 0, 0] }                // a mesh without any triangle is refused
                part.triangleIndices = MeshBuffer(kept)
                return part
            })
        })
        return try await MeshResource(from: changed)
    }

    func show(_ mesh: MeshResource) {
        guard var model = entity.components[ModelComponent.self] else { return }
        model.mesh = mesh
        entity.components.set(model)
    }
}
