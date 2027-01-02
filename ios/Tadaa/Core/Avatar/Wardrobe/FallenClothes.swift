import CryptoKit
import Foundation
import TadaaCloth

/// F8 – how clothes fell on the avatar before. The next time the same outfit is there within seconds, and a jacket over a
/// known shirt only has to fall by itself. iOS may throw these files away; then they are simply made again.
nonisolated struct FallenClothes: DressingMemory {

    private let files: [URL]

    init(_ items: [ScannedItem], on body: FittingBody) {
        let folder = URL.cachesDirectory.appending(path: "Dipakai", directoryHint: .isDirectory)
        try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        files = items.indices.map { last in
            let key = "\(Dressing.version)/\(body.stamp)/" + items[...last].map(\.id.uuidString).joined(separator: "/")
            let name = SHA256.hash(data: Data(key.utf8)).map { String($0, radix: 16) }.joined()
            return folder.appending(path: name)
        }
    }

    func fallen(layer: Int) -> Data? { try? Data(contentsOf: files[layer]) }

    func remember(_ fallen: Data, layer: Int) {
        try? fallen.write(to: files[layer], options: [.atomic, .completeFileProtection])
    }
}
