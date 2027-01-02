import Foundation

/// One piece of clothing with its photos, ready to be made.
public struct Cloth: Sendable {
    public enum Cut: Sendable {
        case top(isOpen: Bool, hasSleeves: Bool, collar: Double)
        case trousers
        var isTop: Bool { if case .top = self { true } else { false } }
    }
    let cut: Cut
    let fabric: Fabric
    let front: GarmentPhoto
    let back: GarmentPhoto?
    let light: SIMD3<Float>
    /// Centimetres.
    public let sizes: [String: Double]

    /// `sizes`: only when somebody knows them better than the photo. `light`: how much the photo has to change to show the
    /// colours in white light.
    public init(cut: Cut, fabric: Fabric, front: GarmentPhoto, back: GarmentPhoto?, sizes: [String: Double]? = nil, light: SIMD3<Float> = SIMD3(1, 1, 1)) {
        (self.cut, self.fabric, self.front, self.back, self.light) = (cut, fabric, front, back, light)
        self.sizes = sizes ?? front.sizes(isTop: cut.isTop)
    }

    func sewn() -> SewnGarment {
        switch cut {
        case .top(let isOpen, let hasSleeves, let collar):
            .top(hasSleeves ? sizes : sizes.filter { !$0.key.contains("lengan") }, fabric: fabric, isOpen: isOpen, hasSleeves: hasSleeves, collar: collar)
        case .trousers: .trousers(sizes, fabric: fabric)
        }
    }
}

/// Somebody with clothes on.
public struct WornOutfit: Sendable {
    public struct Layer: Sendable {
        public let surface: ClothSurface
        public let print: Print
        /// How it fits, per place.
        public let fit: [Fit]
    }
    public let layers: [Layer]
    /// For every triangle of the skin that is drawn, whether it is still to be seen.
    public let visibleSkin: [Bool]
}

/// The skin as it is drawn, in the last pose and without the soles of shoes under it. Finer than what cloth falls on.
public struct DrawnSkin: Sendable {
    let positions: [SIMD3<Float>]
    let triangles: [UInt32]

    public init(positions: [SIMD3<Float>], triangles: [UInt32]) { (self.positions, self.triangles) = (positions, triangles) }
}

/// Where garments ended up earlier, so nobody waits twice for the same outfit. `layer` counts from the inside.
public protocol DressingMemory: Sendable {
    func fallen(layer: Int) -> Data?
    func remember(_ fallen: Data, layer: Int)
}

public enum Dressing {
    /// Changes when the same clothes would fall in another way; older memories are then of no use.
    public static let version = 1

    /// Puts clothes on one after the other, from the inside out: trousers, shirt, jacket. Takes a while; `progress` gets 0...1.
    /// `body`: girths in centimetres. Throws when the task is cancelled.
    public static func wear(_ clothes: [Cloth], on who: Wearer, skin: DrawnSkin, body: [String: Double], memory: (any DressingMemory)? = nil, seconds: Double = 1.6,
                            progress: @Sendable (Double) -> Void) throws -> WornOutfit {
        var (layer, worn, meets) = (who, [SewnGarment](), [[any Obstacle]]())
        for (number, cloth) in clothes.enumerated() {
            var g = cloth.sewn()
            var obstacles = g.obstacles(on: layer)
            if let fallen = memory?.fallen(layer: number), g.recall(fallen) {
                progress(Double(number + 1) / Double(clothes.count))
            } else {
                g.putOn(layer)
                try Drape(g).run(&g, against: obstacles, seconds: seconds, solver: GradientSolver.self) { progress((Double(number) + 0.95 * $0) / Double(clothes.count)) }
                memory?.remember(g.fallen, layer: number)
            }
            for k in obstacles.indices { obstacles[k].go(to: 1) }
            layer = layer.dressed(in: g)
            worn.append(g)
            meets.append(obstacles)
        }
        let covers = worn.map { Cover($0, who: who) }
        let fine = skin.positions.map { Point3(Double($0.x), Double($0.y), Double($0.z)) }
        let faces = skin.triangles.map(Int32.init).triples()
        var layers: [WornOutfit.Layer] = []
        for (number, cloth) in clothes.enumerated() {
            try Task.checkCancellation()
            let g = worn[(number + 1)...].reduce(worn[number]) { $0.tucked(under: $1) }     // what is worn on top presses it in
            let print = Print(g, front: cloth.front, back: cloth.back, light: cloth.light)
            // So no skin comes through a collar.
            let drawn = meets[number].lazy.compactMap { $0 as? SkinObstacle }.first.map { $0.finer(fine, faces) }
            var surface = g.finished(against: meets[number] + [drawn].compactMap(\.self), lift: 0.0035 * Double(number), print: print)
            for cover in covers[(number + 1)...] { surface.keep(cover.visible(surface.positions, surface.triangles, isSkin: false)) }
            layers.append(WornOutfit.Layer(surface: surface, print: print, fit: worn[number].fit(on: who, body: body)))
        }
        var isVisible = [Bool](repeating: true, count: faces.count)
        for cover in covers {
            for (k, isSeen) in cover.visible(skin.positions, skin.triangles, isSkin: true).enumerated() where !isSeen { isVisible[k] = false }
        }
        progress(1)
        return WornOutfit(layers: layers, visibleSkin: isVisible)
    }
}

extension SewnGarment {
    /// The points and the way they got there, as small numbers.
    var fallen: Data {
        var data = Data(capacity: (path.count + 1) * points.count * 12)
        for moment in [points] + path {
            for p in moment { for value in [Float(p.x), Float(p.y), Float(p.z)] { withUnsafeBytes(of: value) { data.append(contentsOf: $0) } } }
        }
        return data
    }

    /// `false` when it belongs to another garment.
    mutating func recall(_ data: Data) -> Bool {
        let count = sewnCount
        guard count > 0, data.count % (count * 12) == 0, data.count >= count * 24 else { return false }
        let all = data.withUnsafeBytes { raw in
            (0..<data.count / 12).map { k in
                Point3(Double(raw.loadUnaligned(fromByteOffset: k * 12, as: Float.self)), Double(raw.loadUnaligned(fromByteOffset: k * 12 + 4, as: Float.self)),
                       Double(raw.loadUnaligned(fromByteOffset: k * 12 + 8, as: Float.self)))
            }
        }
        guard all.allSatisfy({ $0.length < 10 }) else { return false }
        points = Array(all[..<count])
        path = stride(from: count, to: all.count, by: count).map { Array(all[$0..<$0 + count]) }
        return true
    }
}
