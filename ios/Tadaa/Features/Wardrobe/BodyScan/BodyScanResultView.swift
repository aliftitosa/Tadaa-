import SwiftUI

/// Shows the outlines and the measurements before they are used, so a bad photo is easy to spot.
struct BodyScanResultView: View {

    let result: BodyScanResult
    let retry: () -> Void
    let use: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text("Hasil ukur")
                .font(.tdDisplay(36))
                .foregroundStyle(Color.tdText)
                .padding(.trailing, 60)

            HStack(spacing: 8) {
                ForEach(BodyPose.allCases) { pose in
                    BodyOutline(pose: pose, view: result.views[pose])
                }
            }

            ScrollView {
                VStack(spacing: 12) {
                    ForEach(BodyMeasure.allCases) { measure in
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

            if result.heightSpread > 6 {
                Text("Tinggi di tiap foto beda cukup jauh. Kalau hasilnya terasa aneh, coba foto ulang.")
                    .font(.tdBody(14))
                    .foregroundStyle(Color.tdTextMuted)
            }

            Button("Pakai di avatarku", action: use)
                .buttonStyle(.tdPrimary)
            Button("Foto ulang", action: retry)
                .buttonStyle(.tdSecondary)
                .frame(maxWidth: .infinity)
        }
        .padding(16)
    }
}

private struct BodyOutline: View {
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
