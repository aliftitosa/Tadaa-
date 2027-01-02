import Foundation

/// A flat piece of cloth, before sewing. The edges go around it, one after the other.
struct Piece {
    var name: String
    var edges: [(name: String, line: [Point2])]

    func edge(_ name: String) -> [Point2] { edges.first { $0.name == name }?.line ?? [] }

    /// Turned over, for the other side of the body. "_l" becomes "_r".
    func turned(_ name: String) -> Piece {
        Piece(name: name, edges: edges.reversed().map { ($0.name.replacing("_l", with: "_r"), Curves.mirrored($0.line)) })
    }
}

/// Which edge of which piece.
struct EdgeName: Hashable {
    let piece: String
    let edge: String

    init(_ piece: String, _ edge: String) { (self.piece, self.edge) = (piece, edge) }
}

struct Seam {
    let one: EdgeName
    let two: EdgeName
    /// Whether the second edge runs the other way.
    let isTurned: Bool
}
