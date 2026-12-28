import SwiftUI

/// A labelled slider for one property of the avatar.
struct BodySlider: View {
    let title: LocalizedStringResource
    let detail: String?
    @Binding var value: Double
    var range: ClosedRange<Double> = -1...1
    var onEditingChanged: (Bool) -> Void = { _ in }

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

            Slider(value: $value, in: range) {
                Text(title)
            } onEditingChanged: { editing in
                onEditingChanged(editing)
            }
            .tint(Color.tdAccent)
            .accessibilityValue(detail ?? value.formatted(.percent.precision(.fractionLength(0))))
        }
    }
}
