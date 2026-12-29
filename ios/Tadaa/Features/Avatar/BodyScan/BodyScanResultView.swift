import SwiftUI

/// Shows the outlines and the measurements before they are used, so a bad photo is easy to spot.
struct BodyScanResultView: View {

    let result: BodyScanResult
    let correctHeight: (Double) -> Void
    let retry: () -> Void
    let use: () -> Void

    /// Only set once the user corrects it.
    @State private var height: Double?

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text("Hasil ukur")
                .font(.tdDisplay(36))
                .foregroundStyle(Color.tdText)
                .padding(.trailing, 60)

            HStack(spacing: 8) {
                ForEach(BodyPose.allCases) { pose in
                    BodyOutlineCard(pose: pose, view: result.views[pose])
                }
            }

            Stepper(value: heightBinding, in: 120...220) {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Tinggi \(heightBinding.wrappedValue.formatted(.number.precision(.fractionLength(0)))) cm")
                        .font(.tdBody(20, weight: .bold))
                        .foregroundStyle(Color.tdText)
                    Text("Kurang pas? Betulkan sekali aja, nanti diingat.")
                        .font(.tdBody(14))
                        .foregroundStyle(Color.tdTextMuted)
                }
            }

            #if DEBUG
            FaceExportRow(face: result.face)
            #endif

            ScrollView {
                VStack(spacing: 12) {
                    ForEach(BodyMeasure.allCases.filter { $0 != .height }) { measure in
                        if let size = result.measurements[measure] {
                            HStack {
                                Text(measure.title)
                                Spacer()
                                Text("± \(size.formatted(.number.precision(.fractionLength(0)))) cm")
                                    .foregroundStyle(Color.tdAccent)
                            }
                            .accessibilityElement(children: .combine)
                        }
                    }
                }
                .font(.tdBody(16, weight: .semiBold))
                .foregroundStyle(Color.tdText)
            }

            Button("Pakai di avatarku", action: use)
                .buttonStyle(.tdPrimary)
            Button("Foto ulang", action: retry)
                .buttonStyle(.tdSecondary)
                .frame(maxWidth: .infinity)
        }
        .padding(16)
    }

    private var heightBinding: Binding<Double> {
        Binding {
            height ?? (result.measurements[.height] ?? 165).rounded()
        } set: { new in
            height = new
            correctHeight(new)
        }
    }
}

private struct BodyOutlineCard: View {
    let pose: BodyPose
    let view: BodyView?

    var body: some View {
        VStack(spacing: 4) {
            if let image = view?.silhouette.image {
                Image(decorative: image, scale: 1)
                    .resizable()
                    .scaledToFit()
                    .clipShape(.rect(cornerRadius: 12))
            }
            Text(pose.title)
                .font(.tdBody(12, weight: .semiBold, relativeTo: .caption))
                .foregroundStyle(Color.tdTextMuted)
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("Siluet \(pose.title)")
    }
}

#if DEBUG
/// Development only: hands your own face to the notebooks. Not in release builds.
private struct FaceExportRow: View {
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
