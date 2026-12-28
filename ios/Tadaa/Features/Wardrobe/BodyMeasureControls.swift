import SwiftUI

/// F8 – corrects the avatar in centimetres. The avatar reshapes itself until it measures the same.
struct BodyMeasureControls: View {

    let model: WardrobeViewModel

    var body: some View {
        ScrollView {
            VStack(spacing: 12) {
                ForEach(BodyMeasure.allCases) { measure in
                    BodySlider(
                        title: measure.title,
                        detail: model.label(for: measure),
                        value: Binding(
                            get: { model.size(of: measure) },
                            set: { model.setSize($0, of: measure) }
                        ),
                        range: measure.range,
                        onEditingChanged: model.setEditing
                    )
                }
            }
        }
        .containerRelativeFrame(.vertical) { height, _ in height * 0.3 }
        .disabled(model.avatarState != .ready)
    }
}
