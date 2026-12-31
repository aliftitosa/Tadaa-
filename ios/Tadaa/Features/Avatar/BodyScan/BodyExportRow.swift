#if DEBUG
import SwiftUI

/// Development only: hands your own body photos to the notebooks. Not in release builds.
struct BodyExportRow: View {
    let shots: [BodyPose: BodyShot]
    /// Centimetres; a corrected height makes a new file.
    let height: Double

    @State private var file: URL?
    @State private var isReady = false

    var body: some View {
        Group {
            if let file {
                ShareLink("Kirim data badan ke Mac (dev)", item: file)
            } else if isReady {
                Text("Data badannya nggak lengkap, scan ulang dulu (dev)")
            } else {
                Text("Menyiapkan data badan… (dev)")
            }
        }
        .font(.tdBody(14, weight: .semiBold))
        .foregroundStyle(Color.tdAccent)
        .task(id: height) {
            file = await BodyScanExport.write(shots, height: height)
            isReady = true
        }
    }
}
#endif
