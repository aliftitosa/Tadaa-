#if DEBUG
import Foundation

/// Development only: one item of the wardrobe as a single file for `ml/notebooks/avatar/26_scan_barang.ipynb`,
/// which unpacks it with `item.unpack`.
nonisolated enum ItemExport {

    @concurrent
    static func write(_ item: ScannedItem) async -> URL? {
        let folder = ItemStore.folder(of: item)
        guard let files = try? FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil) else { return nil }
        var all: [String: Data] = [:]
        for file in files { all[file.lastPathComponent] = try? Data(contentsOf: file) }
        let name = item.name.lowercased().replacing(" ", with: "_")
        let url = FileManager.default.temporaryDirectory.appending(path: "\(name).barang")
        guard all[ItemFile.about] != nil, let data = try? JSONEncoder().encode(all),
              (try? data.write(to: url, options: [.atomic, .completeFileProtection])) != nil
        else { return nil }
        return url
    }
}
#endif
