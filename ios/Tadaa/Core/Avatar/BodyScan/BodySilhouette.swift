import CoreGraphics
import CoreVideo
import Foundation

/// A body outline in the exact format the model was trained on.
/// Same steps as `rapikan` in `ml/notebooks/avatar/03_bersihkan_data.ipynb`; change both together.
nonisolated struct BodySilhouette: Sendable {

    static let width = 224
    static let height = 256
    private static let margin = 8
    /// The rows the body fills, from the top of the head to the feet.
    static let bodyRows = margin..<height - margin
    static var bodyHeight: Int { bodyRows.count }

    /// Row by row, 0 = background, 255 = body.
    let pixels: [UInt8]
    /// How much of the photo's height the body fills, 0...1.
    let share: Double
    let widthToHeight: Double
    /// Top of the head and tip of the feet in the upright photo, 0...1 from the top left.
    let top: CGPoint
    let bottom: CGPoint

    /// `aspectRatio` is width / height of the upright photo the mask belongs to.
    /// A small `gridHeight` is quicker and good enough to check a pose; photos for the model use 640, like the training data.
    init(mask: CVPixelBuffer, aspectRatio: Double, gridHeight: Int) throws {
        let rows = gridHeight
        let columns = Int((Double(rows) * aspectRatio).rounded())
        let body = try Self.largestRegion(in: Self.grid(from: mask, columns: columns, rows: rows), columns: columns, rows: rows)

        var minRow = rows, maxRow = -1, minColumn = columns, maxColumn = -1
        for row in 0..<rows {
            for column in 0..<columns where body[row * columns + column] {
                minRow = min(minRow, row)
                maxRow = max(maxRow, row)
                minColumn = min(minColumn, column)
                maxColumn = max(maxColumn, column)
            }
        }
        guard minRow > 0, maxRow < rows - 1 else { throw BodyScanError.hint(.stepBack) }

        // Crop to the body, scale it to a fixed height and centre it.
        let cropHeight = maxRow - minRow + 1
        let cropWidth = maxColumn - minColumn + 1
        share = Double(cropHeight) / Double(rows)
        widthToHeight = Double(cropWidth) / Double(cropHeight)

        func middle(of row: Int) -> Double {
            let hits = (minColumn...maxColumn).filter { body[row * columns + $0] }
            return (Double(hits.reduce(0, +)) / Double(hits.count) + 0.5) / Double(columns)
        }
        top = CGPoint(x: middle(of: minRow), y: Double(minRow) / Double(rows))
        bottom = CGPoint(x: middle(of: maxRow), y: Double(maxRow + 1) / Double(rows))

        var crop = [Float](repeating: 0, count: cropWidth * cropHeight)
        for row in 0..<cropHeight {
            for column in 0..<cropWidth where body[(row + minRow) * columns + column + minColumn] {
                crop[row * cropWidth + column] = 255
            }
        }
        let bodyHeight = Self.height - 2 * Self.margin
        let scale = Double(bodyHeight) / Double(cropHeight)
        let bodyWidth = max(1, min(Self.width, Int((Double(cropWidth) * scale).rounded())))
        let resized = Self.resize(crop, width: cropWidth, height: cropHeight, toWidth: bodyWidth, toHeight: bodyHeight)

        var canvas = [UInt8](repeating: 0, count: Self.width * Self.height)
        let left = (Self.width - bodyWidth) / 2
        for row in 0..<bodyHeight {
            for column in 0..<bodyWidth {
                let value = resized[row * bodyWidth + column].rounded()
                canvas[(row + Self.margin) * Self.width + column + left] = UInt8(min(255, max(0, value)))
            }
        }
        pixels = canvas
    }

    /// `false` when a bite is missing from the torso, which happens when Vision loses part of a dark or moving body.
    /// Limits sit below 99 % of the BodyM outlines: at its narrowest the torso is 7 % of the height and half its usual width.
    var isWhole: Bool {
        let widths = (60..<128).map { row in
            Double(pixels[row * Self.width..<(row + 1) * Self.width].count { $0 > 127 }) / Double(Self.height - 2 * Self.margin)
        }.sorted()
        return widths[0] >= 0.07 && widths[0] >= 0.45 * widths[widths.count / 2]
    }

    /// 0...1 values for the model, mirrored when asked.
    func modelInput(mirrored: Bool) -> [Float] {
        var input = [Float](repeating: 0, count: pixels.count)
        for row in 0..<Self.height {
            for column in 0..<Self.width {
                let source = mirrored ? Self.width - 1 - column : column
                input[row * Self.width + column] = Float(pixels[row * Self.width + source]) / 255
            }
        }
        return input
    }

    /// For showing the outline to the user.
    var image: CGImage? {
        guard let provider = CGDataProvider(data: Data(pixels) as CFData) else { return nil }
        return CGImage(
            width: Self.width, height: Self.height, bitsPerComponent: 8, bitsPerPixel: 8, bytesPerRow: Self.width,
            space: CGColorSpaceCreateDeviceGray(), bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.none.rawValue),
            provider: provider, decode: nil, shouldInterpolate: true, intent: .defaultIntent
        )
    }

    // MARK: Steps

    private static func grid(from mask: CVPixelBuffer, columns: Int, rows: Int) throws -> [Bool] {
        CVPixelBufferLockBaseAddress(mask, .readOnly)
        defer { CVPixelBufferUnlockBaseAddress(mask, .readOnly) }
        guard let base = CVPixelBufferGetBaseAddress(mask) else { throw BodyScanError.hint(.noPerson) }
        let bytes = base.assumingMemoryBound(to: UInt8.self)
        let bytesPerRow = CVPixelBufferGetBytesPerRow(mask)
        let maskWidth = CVPixelBufferGetWidth(mask)
        let maskHeight = CVPixelBufferGetHeight(mask)

        var grid = [Bool](repeating: false, count: columns * rows)
        for row in 0..<rows {
            let y = min(maskHeight - 1, (2 * row + 1) * maskHeight / (2 * rows))
            for column in 0..<columns {
                let x = min(maskWidth - 1, (2 * column + 1) * maskWidth / (2 * columns))
                grid[row * columns + column] = bytes[y * bytesPerRow + x] > 127
            }
        }
        return grid
    }

    /// Keeps the biggest connected shape; the rest is noise, or somebody else.
    private static func largestRegion(in grid: [Bool], columns: Int, rows: Int) throws -> [Bool] {
        var visited = [Bool](repeating: false, count: grid.count)
        var largest: [Int] = []
        var total = 0
        for start in grid.indices where grid[start] && !visited[start] {
            var region = [start]
            visited[start] = true
            var next = 0
            while next < region.count {
                let index = region[next]
                next += 1
                let column = index % columns
                func visit(_ neighbour: Int) {
                    guard grid[neighbour], !visited[neighbour] else { return }
                    visited[neighbour] = true
                    region.append(neighbour)
                }
                if column > 0 { visit(index - 1) }
                if column < columns - 1 { visit(index + 1) }
                if index >= columns { visit(index - columns) }
                if index < grid.count - columns { visit(index + columns) }
            }
            total += region.count
            if region.count > largest.count { largest = region }
        }
        guard largest.count > grid.count / 50 else { throw BodyScanError.hint(.noPerson) }
        guard Double(largest.count) > 0.8 * Double(total) else { throw BodyScanError.hint(.crowded) }

        var body = [Bool](repeating: false, count: grid.count)
        for index in largest { body[index] = true }
        return body
    }

    /// Bilinear with averaging when shrinking, like Pillow's `Image.BILINEAR` used for the training data.
    private static func resize(_ source: [Float], width: Int, height: Int, toWidth: Int, toHeight: Int) -> [Float] {
        let columnWeights = weights(from: width, to: toWidth)
        let rowWeights = weights(from: height, to: toHeight)

        var narrow = [Float](repeating: 0, count: toWidth * height)
        for row in 0..<height {
            for column in 0..<toWidth {
                let (first, factors) = columnWeights[column]
                var sum: Float = 0
                for (offset, factor) in factors.enumerated() {
                    sum += source[row * width + first + offset] * factor
                }
                narrow[row * toWidth + column] = sum
            }
        }
        var result = [Float](repeating: 0, count: toWidth * toHeight)
        for row in 0..<toHeight {
            let (first, factors) = rowWeights[row]
            for (offset, factor) in factors.enumerated() {
                for column in 0..<toWidth {
                    result[row * toWidth + column] += narrow[(first + offset) * toWidth + column] * factor
                }
            }
        }
        return result
    }

    private static func weights(from count: Int, to newCount: Int) -> [(first: Int, factors: [Float])] {
        let scale = Double(count) / Double(newCount)
        let support = max(scale, 1)
        return (0..<newCount).map { index in
            let center = (Double(index) + 0.5) * scale
            let first = max(0, Int(center - support + 0.5))
            let last = max(first + 1, min(count, Int(center + support + 0.5)))
            let raw = (first..<last).map { max(0, 1 - abs((Double($0) + 0.5 - center) / support)) }
            let sum = raw.reduce(0, +)
            return (first, raw.map { Float($0 / sum) })
        }
    }
}
