import SwiftUI

/// F8 – over the avatar while clothes are falling on it.
struct FittingStatus: View {
    let fitting: AvatarStore.Fitting

    var body: some View {
        if case .working(let share) = fitting {
            HStack(spacing: 10) {
                ProgressView(value: share)
                    .progressViewStyle(.circular)
                    .tint(Color.tdAccent)
                Text("Lagi dipakein, \(share.formatted(.percent.precision(.fractionLength(0))))")
                    .font(.tdBody(15, weight: .semiBold))
                    .foregroundStyle(Color.tdText)
                    .monospacedDigit()
            }
            .padding(.horizontal, 16)
            .padding(.vertical, 10)
            .background(Color.tdSurface, in: .capsule)
            .padding(12)
            .accessibilityElement(children: .combine)
        }
    }
}
