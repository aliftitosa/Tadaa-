import Foundation

/// Even triangles inside a closed outline, which keeps its points. Delaunay (Bowyer-Watson).
enum Triangulation {

    static func fill(_ outline: [Point2], size: Double) -> (points: [Point2], faces: [SIMD3<Int32>]) {
        var points = outline
        let near = NearestPoints(outline.map { Point3($0.x, $0.y, 0) }, size: size * 2)
        let (low, high) = outline.reduce((Point2(repeating: .infinity), Point2(repeating: -.infinity))) { (pointwiseMin($0.0, $1), pointwiseMax($0.1, $1)) }
        let rows = Int(((high.y - low.y) / (size * 0.75.squareRoot())).rounded(.up))
        for row in 0..<max(rows, 1) {
            let y = low.y + Double(row) * size * 0.75.squareRoot()
            var x = low.x + Double(row % 2) * size / 2
            while x < high.x {
                let p = Point2(x, y)
                if isInside(p, outline), near.distance(to: Point3(x, y, 0), reach: size) > 0.62 * size { points.append(p) }
                x += size
            }
        }
        var faces = delaunay(points).filter { f in
            let (a, b, c) = (points[Int(f.x)], points[Int(f.y)], points[Int(f.z)])
            return abs((b - a).cross(c - a)) > 1e-9 && isInside((a + b + c) / 3, outline)
        }
        for k in faces.indices {
            let (a, b, c) = (points[Int(faces[k].x)], points[Int(faces[k].y)], points[Int(faces[k].z)])
            if (b - a).cross(c - a) < 0 { faces[k] = SIMD3(faces[k].x, faces[k].z, faces[k].y) }
        }
        // Points on the inside find their even place.
        let links = Neighbours(faces, count: points.count)
        for _ in 0..<20 {
            let old = points
            for k in outline.count..<max(points.count, outline.count) {
                let range = links.start[k]..<links.start[k + 1]
                guard !range.isEmpty else { continue }
                points[k] = range.reduce(Point2.zero) { $0 + old[Int(links.index[$1])] } / Double(range.count)
            }
        }
        return (points, faces)
    }

    static func isInside(_ p: Point2, _ outline: [Point2]) -> Bool {
        var inside = false
        var b = outline[outline.count - 1]
        for a in outline {
            if (a.y > p.y) != (b.y > p.y), p.x < (b.x - a.x) * (p.y - a.y) / (b.y - a.y) + a.x { inside.toggle() }
            b = a
        }
        return inside
    }

    private struct Triangle {
        var a: Int32, b: Int32, c: Int32
        /// The triangle on the other side of the edge opposite to a, b and c; -1 for none.
        var across: SIMD3<Int32>
        var isGone = false
    }

    static func delaunay(_ given: [Point2]) -> [SIMD3<Int32>] {
        // A tiny shift, different for every point: four points on one circle have no answer otherwise.
        var state: UInt64 = 0x9E37_79B9_7F4A_7C15
        func noise() -> Double {
            state ^= state << 13
            state ^= state >> 7
            state ^= state << 17
            return (Double(state % 2001) / 1000 - 1) * 1e-7
        }
        var points = given.map { $0 + Point2(noise(), noise()) }
        let n = Int32(given.count)
        let (low, high) = points.reduce((Point2(repeating: .infinity), Point2(repeating: -.infinity))) { (pointwiseMin($0.0, $1), pointwiseMax($0.1, $1)) }
        let (middle, reach) = ((low + high) / 2, max(high.x - low.x, high.y - low.y) * 20 + 1)
        points += [middle + Point2(-reach, -reach), middle + Point2(reach, -reach), middle + Point2(0, reach)]
        var triangles = [Triangle(a: n, b: n + 1, c: n + 2, across: SIMD3(repeating: -1))]

        func holds(_ t: Triangle, _ p: Point2) -> Bool {              // inside its circle
            let (a, b, c) = (points[Int(t.a)] - p, points[Int(t.b)] - p, points[Int(t.c)] - p)
            return a.dot(a) * b.cross(c) - b.dot(b) * a.cross(c) + c.dot(c) * a.cross(b) > 0
        }
        // Neighbouring points one after the other, so the walk to the next one stays short.
        let order = (0..<given.count).sorted { i, j in
            let (r, s) = (Int((points[i].y - low.y) * 40), Int((points[j].y - low.y) * 40))
            return r != s ? r < s : (r % 2 == 0 ? points[i].x < points[j].x : points[i].x > points[j].x)
        }
        var last = 0
        for index in order {
            let p = points[index]
            var here = last
            walk: while true {
                let t = triangles[here]
                let (a, b, c) = (points[Int(t.a)], points[Int(t.b)], points[Int(t.c)])
                for (one, two, next) in [(b, c, t.across.x), (c, a, t.across.y), (a, b, t.across.z)] where next >= 0 && (two - one).cross(p - one) < 0 {
                    here = Int(next)
                    continue walk
                }
                break
            }
            // Take away every triangle whose circle holds the point, and connect the hole's edge to it.
            var gone = [here]
            triangles[here].isGone = true
            var edge: [(Int32, Int32, Int32)] = []
            var k = 0
            while k < gone.count {
                let t = triangles[gone[k]]
                k += 1
                for (one, two, next) in [(t.b, t.c, t.across.x), (t.c, t.a, t.across.y), (t.a, t.b, t.across.z)] {
                    if next < 0 { edge.append((one, two, -1)); continue }
                    if triangles[Int(next)].isGone { continue }
                    if holds(triangles[Int(next)], p) {
                        triangles[Int(next)].isGone = true
                        gone.append(Int(next))
                    } else {
                        edge.append((one, two, next))
                    }
                }
            }
            var starts: [Int32: Int32] = [:], ends: [Int32: Int32] = [:]
            let first = triangles.count
            for (number, (one, two, next)) in edge.enumerated() {
                let me = Int32(first + number)
                triangles.append(Triangle(a: Int32(index), b: one, c: two, across: SIMD3(next, -1, -1)))
                starts[one] = me
                ends[two] = me
                if next >= 0 {
                    let other = triangles[Int(next)]
                    if other.b == two && other.c == one { triangles[Int(next)].across.x = me }
                    if other.c == two && other.a == one { triangles[Int(next)].across.y = me }
                    if other.a == two && other.b == one { triangles[Int(next)].across.z = me }
                }
            }
            for k in first..<triangles.count {
                triangles[k].across.y = starts[triangles[k].c] ?? -1        // shares the edge from c to the new point
                triangles[k].across.z = ends[triangles[k].b] ?? -1
            }
            last = first
        }
        return triangles.filter { !$0.isGone && $0.a < n && $0.b < n && $0.c < n }.map { SIMD3($0.a, $0.b, $0.c) }
    }
}
