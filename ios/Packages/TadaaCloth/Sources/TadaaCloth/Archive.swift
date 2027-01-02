import Foundation

public enum ArchiveError: Error {
    case notOurs
    case missing(String)
    case damaged
}

/// Several files in one, written by `ml/scripts/phone.py`: "TADA", the length of the list, the list as JSON
/// (name -> place and length), then everything one after the other.
public struct Archive: Sendable {
    private let content: Data
    private let list: [String: [Int]]
    private let start: Int

    public init(_ content: Data) throws {
        guard content.count > 8, content.prefix(4) == Data("TADA".utf8) else { throw ArchiveError.notOurs }
        let long = content.dropFirst(4).prefix(4).enumerated().reduce(0) { $0 + Int($1.element) << (8 * $1.offset) }
        guard content.count >= 8 + long else { throw ArchiveError.damaged }
        list = try JSONDecoder().decode([String: [Int]].self, from: content.dropFirst(8).prefix(long))
        start = 8 + long
        self.content = content
        guard list.values.allSatisfy({ $0.count == 2 && $0[0] >= 0 && $0[1] >= 0 && start + $0[0] + $0[1] <= content.count }) else { throw ArchiveError.damaged }
    }

    public var names: [String] { list.keys.sorted() }

    public func data(_ name: String) throws -> Data {
        guard let place = list[name] else { throw ArchiveError.missing(name) }
        let first = content.startIndex + start + place[0]
        return content.subdata(in: first..<first + place[1])
    }

    public func numbers<Number: BitwiseCopyable>(_ name: String, as type: Number.Type) throws -> [Number] {
        let data = try data(name)
        let size = MemoryLayout<Number>.size
        return data.withUnsafeBytes { bytes in (0..<data.count / size).map { bytes.loadUnaligned(fromByteOffset: $0 * size, as: Number.self) } }
    }
}

extension Array where Element: SIMDScalar {
    func triples() -> [SIMD3<Element>] { stride(from: 0, to: count - 2, by: 3).map { SIMD3(self[$0], self[$0 + 1], self[$0 + 2]) } }
}
