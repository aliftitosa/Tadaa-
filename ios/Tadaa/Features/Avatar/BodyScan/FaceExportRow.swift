#if DEBUG
import SwiftUI

/// Development only: hands your own face to the notebooks. Not in release builds.
struct FaceExportRow: View {
    let face: FaceScan

    @State private var file: URL?

    var body: some View {
        Group {
            if let file {
                ShareLink("Kirim data muka ke Mac (dev)", item: file)
            } else {
                Text("Menyiapkan data muka… (dev)")
            }
        }
        .font(.tdBody(14, weight: .semiBold))
        .foregroundStyle(Color.tdAccent)
        .task { file = FaceScanExport(face)?.write() }
    }
}
#endif
