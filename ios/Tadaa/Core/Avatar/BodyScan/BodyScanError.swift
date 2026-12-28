import Foundation

nonisolated enum BodyScanError: Error {
    case noFloor
    case noPerson
    case cutOff
    case crowded
    case implausibleHeight
    case modelMismatch

    /// Shown and read out loud.
    var message: String {
        switch self {
        case .noFloor: "Lantainya belum kebaca. Arahkan kamera ke lantai dulu, ya."
        case .noPerson: "Badanmu belum kelihatan. Coba berdiri di tengah."
        case .cutOff: "Kepala atau kakimu kepotong. Coba mundur sedikit."
        case .crowded: "Ada orang lain di foto. Coba sendirian dulu, ya."
        case .implausibleHeight: "Tinggi badannya belum kebaca dengan benar. Coba geser posisi HP-nya."
        case .modelMismatch: "Modelnya belum bisa dibuka."
        }
    }
}
