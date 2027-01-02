import Foundation
import Observation

/// F9 – everything the user scanned. Kept on this iPhone only, one folder per item.
@Observable
final class ItemStore {

    private(set) var items: [ScannedItem] = []

    private nonisolated static let root = URL.applicationSupportDirectory.appending(path: "Lemari", directoryHint: .isDirectory)

    func load() async {
        items = await Self.read()
    }

    func add(_ sides: [FlatPhoto], as kind: ItemKind) async throws {
        guard let front = sides.first else { return }
        let item = ScannedItem(id: UUID(), name: name(for: kind), kind: kind, date: .now, scale: FlatPhoto.scale, white: front.white)
        try await Self.write(item, sides: sides)
        items.insert(item, at: 0)
    }

    /// `model` is moved into the wardrobe.
    func add(model: URL, as kind: ItemKind) async throws {
        let item = ScannedItem(id: UUID(), name: name(for: kind), kind: kind, date: .now, scale: nil, white: nil)
        try await Self.write(item, model: model)
        items.insert(item, at: 0)
    }

    func remove(_ item: ScannedItem) {
        do {
            try FileManager.default.removeItem(at: Self.folder(of: item))
            items.removeAll { $0.id == item.id }
        } catch {
            print("Item could not be removed: \(error)")
        }
    }

    nonisolated static func folder(of item: ScannedItem) -> URL {
        root.appending(path: item.id.uuidString, directoryHint: .isDirectory)
    }

    /// Items that came along with the avatar: "barang/<id>/<file>" -> content. Those already here stay as they are.
    @concurrent
    static func adopt(_ files: [String: Data]) async throws -> [ScannedItem] {
        let known = [ItemFile.about, ItemFile.front, ItemFile.frontMask, ItemFile.back, ItemFile.backMask, ItemFile.picture]
        var folders: [UUID: [String: Data]] = [:]
        for (path, data) in files {
            let parts = path.split(separator: "/").map(String.init)
            guard parts.count == 3, let id = UUID(uuidString: parts[1]), known.contains(parts[2]) else { continue }
            folders[id, default: [:]][parts[2]] = data
        }
        var items: [ScannedItem] = []
        for (id, content) in folders {
            guard let about = content[ItemFile.about], let item = try? JSONDecoder().decode(ScannedItem.self, from: about), item.id == id else { continue }
            if !FileManager.default.fileExists(atPath: folder(of: item).path(percentEncoded: false)) {
                try await write(item) { folder in
                    for (name, data) in content where name != ItemFile.about { try save(data, to: folder.appending(path: name)) }
                }
            }
            items.append(item)
        }
        return items.sorted { $0.name < $1.name }
    }

    private func name(for kind: ItemKind) -> String {
        "\(kind.title) \(items.count(where: { $0.kind == kind }) + 1)"
    }

    // MARK: Files, off the main actor

    @concurrent
    private static func read() async -> [ScannedItem] {
        let folders = (try? FileManager.default.contentsOfDirectory(at: root, includingPropertiesForKeys: nil)) ?? []
        return folders
            .compactMap { try? JSONDecoder().decode(ScannedItem.self, from: Data(contentsOf: $0.appending(path: ItemFile.about))) }
            .sorted { $0.date > $1.date }
    }

    @concurrent
    private static func write(_ item: ScannedItem, sides: [FlatPhoto]) async throws {
        try await write(item) { folder in
            let names = [(ItemFile.front, ItemFile.frontMask), (ItemFile.back, ItemFile.backMask)]
            for (side, name) in zip(sides, names) {
                try save(side.photo, to: folder.appending(path: name.0))
                try save(side.mask, to: folder.appending(path: name.1))
            }
            if let front = sides.first {
                try save(front.picture, to: folder.appending(path: ItemFile.picture))
            }
        }
    }

    @concurrent
    private static func write(_ item: ScannedItem, model: URL) async throws {
        try await write(item) { folder in
            try FileManager.default.moveItem(at: model, to: folder.appending(path: ItemFile.model))
        }
    }

    /// Half an item is worse than none, so a folder that cannot be completed is taken away again.
    @concurrent
    private static func write(_ item: ScannedItem, files: @Sendable (URL) throws -> Void) async throws {
        let folder = folder(of: item)
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        do {
            try files(folder)
            try save(JSONEncoder().encode(item), to: folder.appending(path: ItemFile.about))
        } catch {
            try? FileManager.default.removeItem(at: folder)
            throw error
        }
    }

    private nonisolated static func save(_ data: Data, to url: URL) throws {
        try data.write(to: url, options: [.atomic, .completeFileProtection])
    }
}
