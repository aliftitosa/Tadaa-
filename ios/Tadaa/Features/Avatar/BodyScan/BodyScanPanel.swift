import SwiftUI
import UIKit

/// One short sentence at a time, large enough to read from three steps away.
struct BodyScanPanel: View {

    let model: BodyScanViewModel

    @Environment(\.openURL) private var openURL

    var body: some View {
        VStack(spacing: 14) {
            if let step {
                ScanProgress(step: step, hasBody: model.part == .everything, isOnLime: isGood)
            }
            Text(message)
                .font(.tdDisplay(34, relativeTo: .title))
                .foregroundStyle(isGood ? Color.tdOnAccent : Color.tdText)
                .contentTransition(.opacity)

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
        case .face(_, nil), .posing(_, nil), .counting, .processing: true
        default: false
        }
    }

    private var step: ScanProgress.Step? {
        switch model.phase {
        case .face(let pose, _): .face(pose)
        case .introducingBody: .body(.front)
        case .instructing(let pose), .posing(let pose, _), .counting(let pose, _): .body(pose)
        default: nil
        }
    }

    private var message: String {
        switch model.phase {
        case .starting: "Pegang HP di depan muka"
        case .face(let pose, .turnMore): pose.instruction
        case .face(_, let hint): hint?.message ?? "Pas! Tahan…"
        case .introducingBody: "Mukanya beres! Pakai baju yang ngepas, sandarin HP-nya, terus mundur"
        case .denied: "Tadaa butuh izin kamera"
        case .unsupported: "iPhone ini belum bisa mengukur badan"
        case .cameraFailed: "Kameranya nggak kebuka"
        case .posing(.front, .noPerson), .posing(.front, .stepBack): "Sandarin HP-nya, terus mundur sampai kakimu kelihatan"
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

/// Two stages with their own steps, so it is always clear what is done and what comes next.
private struct ScanProgress: View {
    enum Step {
        case face(FacePose)
        case body(BodyPose)
    }

    let step: Step
    let hasBody: Bool
    let isOnLime: Bool

    var body: some View {
        HStack(alignment: .top, spacing: 16) {
            ScanStage(title: "1. Muka", count: FacePose.allCases.count, reached: faceSteps, isCurrent: isFace, isOnLime: isOnLime)
            if hasBody {
                ScanStage(title: "2. Badan", count: BodyPose.allCases.count, reached: bodySteps, isCurrent: !isFace, isOnLime: isOnLime)
            }
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(isFace
            ? "Tahap 1, muka, langkah \(faceSteps) dari \(FacePose.allCases.count)"
            : "Tahap 2, badan, langkah \(bodySteps) dari \(BodyPose.allCases.count)")
    }

    private var isFace: Bool {
        if case .face = step { true } else { false }
    }

    private var faceSteps: Int {
        if case .face(let pose) = step { pose.rawValue + 1 } else { FacePose.allCases.count }
    }

    private var bodySteps: Int {
        if case .body(let pose) = step { pose.rawValue + 1 } else { 0 }
    }
}

private struct ScanStage: View {
    let title: LocalizedStringKey
    let count: Int
    let reached: Int
    let isCurrent: Bool
    let isOnLime: Bool

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(title)
                .font(.tdBody(13, weight: .bold))
                .foregroundStyle(isOnLime ? Color.tdOnAccent : isCurrent ? Color.tdText : Color.tdTextMuted)
            HStack(spacing: 4) {
                ForEach(0..<count, id: \.self) { index in
                    Capsule()
                        .fill(isOnLime ? Color.tdOnAccent.opacity(index < reached ? 1 : 0.2)
                            : index < reached ? Color.tdAccent : Color.tdHairline)
                        .frame(height: 8)
                }
            }
        }
    }
}
