import SwiftUI
import UIKit

/// One short sentence at a time, large enough to read from three steps away.
struct BodyScanPanel: View {

    let model: BodyScanViewModel

    @Environment(\.openURL) private var openURL

    var body: some View {
        VStack(spacing: 14) {
            if let pose = currentPose {
                BodyScanProgress(current: pose)
            }
            Text(message)
                .font(.tdDisplay(34, relativeTo: .title))
                .foregroundStyle(isGood ? Color.tdOnAccent : Color.tdText)
                .contentTransition(.opacity)
            if isSettingUp {
                Text("Paling pas pakai baju ketat dan celana pendek")
                    .font(.tdBody(17, weight: .semiBold))
                    .foregroundStyle(Color.tdTextMuted)
            }

            if let button {
                Button(button.title, action: button.action)
                    .buttonStyle(.tdPrimary)
            }
        }
        .multilineTextAlignment(.center)
        .frame(maxWidth: .infinity)
        .padding(20)
        .background(isGood ? Color.tdLime : Color.tdSurface, in: .rect(cornerRadius: 28))
        .animation(.easeOut(duration: 0.2), value: isGood)
    }

    /// Lime means: stay like this.
    private var isGood: Bool {
        switch model.phase {
        case .posing(_, nil), .counting, .processing: true
        default: false
        }
    }

    private var isSettingUp: Bool {
        switch model.phase {
        case .starting, .posing(.front, .noPerson), .posing(.front, .stepBack): true
        default: false
        }
    }

    private var currentPose: BodyPose? {
        switch model.phase {
        case .instructing(let pose), .posing(let pose, _), .counting(let pose, _): pose
        default: nil
        }
    }

    private var message: String {
        switch model.phase {
        case .starting: "Sandarkan HP, lalu mundur"
        case .denied: "Tadaa butuh izin kamera"
        case .unsupported: "iPhone ini belum bisa mengukur badan"
        case .cameraFailed: "Kameranya nggak kebuka"
        case .posing(.front, .noPerson), .posing(.front, .stepBack): "Sandarkan HP, lalu mundur sampai kakimu kelihatan"
        case .instructing(let pose): pose.instruction
        case .posing(_, let hint): hint?.message ?? "Pas! Tahan…"
        case .counting: "Tahan…"
        case .processing: "Sip!"
        case .done: "Selesai"
        case .failed(let message): message
        }
    }

    private var button: (title: LocalizedStringKey, action: () -> Void)? {
        switch model.phase {
        case .cameraFailed, .failed: (title: "Coba lagi", action: model.begin)
        case .denied: (title: "Buka Pengaturan", action: {
            if let url = URL(string: UIApplication.openSettingsURLString) { openURL(url) }
        })
        default: nil
        }
    }
}

private struct BodyScanProgress: View {
    let current: BodyPose

    var body: some View {
        HStack(spacing: 8) {
            ForEach(BodyPose.allCases) { pose in
                Capsule()
                    .fill(pose.rawValue <= current.rawValue ? Color.tdAccent : Color.tdHairline)
                    .frame(height: 8)
            }
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("Foto \(current.rawValue + 1) dari \(BodyPose.allCases.count)")
    }
}
