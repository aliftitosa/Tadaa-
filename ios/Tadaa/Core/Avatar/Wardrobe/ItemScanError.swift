import Foundation

nonisolated enum ItemScanError: Error {
    case noFloor
    case nothingThere
    case cutOff
    case camera
    case tooSmall

    var message: String {
        switch self {
        case .noFloor: "Lantainya belum kebaca. Gerakin HP pelan-pelan di atas lantai dulu."
        case .nothingThere: "Bajunya nggak kelihatan. Coba lantai yang warnanya beda dari bajunya."
        case .cutOff: "Bajunya kepotong. Naikin HP-nya sampai semuanya masuk."
        case .camera: "Fotonya gagal diambil. Coba sekali lagi."
        case .tooSmall: "Area fotonya kekecilan. Naikin HP-nya sedikit."
        }
    }
}
