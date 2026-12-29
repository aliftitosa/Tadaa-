import SwiftUI

/// F2 – the end of a scan of the head alone: the photos that were taken, so a blurred one is easy to spot.
struct HeadScanResultView: View {

    let face: FaceScan
    let retry: () -> Void
    let done: () -> Void

    private let columns = [GridItem(.adaptive(minimum: 96), spacing: 8)]

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text("Muka selesai")
                .font(.tdDisplay(36))
                .foregroundStyle(Color.tdText)
                .padding(.trailing, 60)

            ScrollView {
                LazyVGrid(columns: columns, spacing: 8) {
                    ForEach(FacePose.allCases) { pose in
                        if let shot = face.shots[pose] {
                            Image(decorative: shot.image, scale: 1)
                                .resizable()
                                .scaledToFit()
                                .clipShape(.rect(cornerRadius: 12))
                        }
                    }
                }
            }

            #if DEBUG
            FaceExportRow(face: face)
            #endif

            Button("Selesai", action: done)
                .buttonStyle(.tdPrimary)
            Button("Scan ulang", action: retry)
                .buttonStyle(.tdSecondary)
                .frame(maxWidth: .infinity)
        }
        .padding(16)
    }
}
