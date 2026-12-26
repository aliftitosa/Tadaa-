import SwiftUI

/// Three body sliders. Wording stays neutral: no label judges a body (PRD, "Menerima diri").
struct BodyShapeControls: View {

    @Bindable var model: WardrobeViewModel

    var body: some View {
        VStack(spacing: 12) {
            BodySlider(title: "Tinggi", detail: model.heightLabel, value: $model.shape.height)
            BodySlider(title: "Lingkar badan", detail: nil, value: $model.shape.girth)
            BodySlider(title: "Siluet", detail: "feminin – maskulin", value: $model.shape.silhouette)
        }
        .disabled(model.avatarState != .ready)
    }
}

private struct BodySlider: View {
    let title: LocalizedStringKey
    let detail: String?
    @Binding var value: Double

    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            HStack {
                Text(title)
                Spacer()
                if let detail {
                    Text(detail)
                        .foregroundStyle(Color.tdAccent)
                }
            }
            .font(.tdBody(15, weight: .semiBold))
            .foregroundStyle(Color.tdText)

            Slider(value: $value, in: -1...1) { Text(title) }
                .tint(Color.tdAccent)
        }
    }
}
