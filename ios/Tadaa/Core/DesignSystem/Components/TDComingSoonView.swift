import SwiftUI

/// Placeholder for tabs whose feature lands in a later stage of the PRD timeline.
struct TDComingSoonView: View {
    let title: LocalizedStringKey
    let message: LocalizedStringKey
    var actionTitle: LocalizedStringKey? = nil
    var action: (() -> Void)? = nil

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            TDSticker(text: "segera", angle: -6)
            Text(title)
                .font(.tdDisplay(44))
                .foregroundStyle(Color.tdText)
            Text(message)
                .font(.tdBody(17))
                .foregroundStyle(Color.tdTextMuted)
                .fixedSize(horizontal: false, vertical: true)
            if let actionTitle, let action {
                Button(actionTitle, action: action)
                    .buttonStyle(.tdPrimary)
                    .padding(.top, 8)
            }
            Spacer()
        }
        .padding(.horizontal, 24)
        .padding(.top, 32)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .background(Color.tdBackground)
    }
}
