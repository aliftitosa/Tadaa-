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
