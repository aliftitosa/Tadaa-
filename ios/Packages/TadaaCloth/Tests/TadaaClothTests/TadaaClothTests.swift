import Foundation
import Testing
@testable import TadaaCloth

/// Photos drawn here instead of taken, so the right answer is known.
private func photo(width: Int = 800, height: Int = 800, scale: Double, isTop: Bool, _ isGarment: (Double, Double) -> Bool) throws -> GarmentPhoto {
    var (mask, pixels) = ([Bool](), [UInt8]())
    for y in 0..<height {
        for x in 0..<width {
            let isOn = isGarment(Double(x) * scale * 100, Double(y) * scale * 100)
            mask.append(isOn)
            pixels += isOn ? [30, 60, 160, 255] : [230, 230, 230, 255]
        }
    }
    return try GarmentPhoto(pixels: pixels, isGarment: mask, width: width, height: height, scale: scale, isTop: isTop)
}

/// 50 wide, 70 long; sleeves of 20 wide that hang down a little, all in centimetres.
private func isShirt(_ x: Double, _ y: Double) -> Bool {
    let (u, v) = (abs(x - 50), y - 15)
    if u < 25, v > max(0, (u - 9) * 0.4), v < 70 { return true }
    let (along, across) = ((u - 22) * 0.8 + (v - 4) * 0.6, -(u - 22) * 0.6 + (v - 4) * 0.8)
    return along > 0 && along < 28 && across > -1 && across < 19
}

private func isTrousers(_ x: Double, _ y: Double) -> Bool {
    let (u, v) = (abs(x - 50), y - 5)
    guard v > 0, v < 90 else { return false }
    let outside = 20 + min(v, 25) * 0.28 + max(0, v - 25) * 0.05
    return u < outside && (v < 28 || u > 0.5 + (v - 28) * 0.14)
}

@Test func sizesOfAShirt() throws {
    let sizes = try photo(scale: 0.00125, isTop: true, isShirt).sizes(isTop: true)
    #expect(abs((sizes["lebar_dada"] ?? 0) - 50) < 1.5)
    #expect(abs((sizes["panjang"] ?? 0) - 70) < 1.5)
}

@Test func sizesOfTrousers() throws {
    let sizes = try photo(scale: 0.00125, isTop: false, isTrousers).sizes(isTop: false)
    #expect(abs((sizes["lebar_pinggang"] ?? 0) - 40) < 1.5)
    #expect(abs((sizes["pesak"] ?? 0) - 28) < 1.5)
}

@Test func legsThatTouchAreRefused() {
    #expect(throws: GarmentPhotoError.self) { try photo(scale: 0.00125, isTop: false) { x, y in abs(x - 50) < 25 && y > 5 && y < 95 } }
}

@Test func sewingKeepsTheSizeOfTheCloth() {
    let g = SewnGarment.top(["lebar_dada": 56, "panjang": 74, "lebar_bahu": 49, "panjang_lengan": 24, "lebar_lengan": 21.5], fabric: .jersey)
    let area = g.corner.reduce(0.0) { sum, c in
        let (a, b, d) = (g.flat[Int(c.x)], g.flat[Int(c.y)], g.flat[Int(c.z)])
        return sum + abs((b - a).cross(d - a)) / 2
    }
    #expect(abs(area - 0.891) < 0.001)                              // the same as `cloth.py`
    #expect(g.sewnCount < g.flat.count)
}

@Test func solverFindsTheAnswer() {
    // 1 2 3 ... through a table with 4 on the diagonal and -1 next to it.
    let n = 200
    var entries: [(row: Int32, column: Int32, value: Double)] = []
    for k in 0..<n {
        entries.append((Int32(k), Int32(k), 3))
        if k > 0 { entries += [(Int32(k), Int32(k - 1), -1), (Int32(k - 1), Int32(k), -1)] }
    }
    var solver = GradientSolver(SparseSystem(count: n, entries: entries))
    solver.prepare(extra: [Double](repeating: 1, count: n))
    func at(_ k: Int) -> Double { k < 0 || k >= n ? 0 : Double(k + 1) }
    let b = (0..<n).map { Point3(repeating: 4 * at($0) - at($0 - 1) - at($0 + 1)) }
    var x = [Point3](repeating: .zero, count: n)
    solver.solve(b, &x)
    #expect(x.indices.allSatisfy { abs(x[$0].y - at($0)) < 0.01 })
}

@Test func brokenFilesAreRefused() {
    #expect(throws: ArchiveError.self) { try Archive(Data("PK rubbish".utf8)) }
    #expect(throws: (any Error).self) { try Archive(Data("TADA".utf8) + Data([255, 255, 255, 127]) + Data(count: 20)) }
}
