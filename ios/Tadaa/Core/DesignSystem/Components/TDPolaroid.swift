import SwiftUI

/// White instant-photo frame with an optional handwritten-style caption.
struct TDPolaroid<Content: View>: View {
    var caption: LocalizedStringKey? = nil
    var angle: Double = -4
    @ViewBuilder var content: Content

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            content
                .clipShape(RoundedRectangle(cornerRadius: 20, style: .continuous))
            if let caption {
                Text(caption)
                    .font(.tdBody(13, weight: .semiBold))
                    .foregroundStyle(Color.tdOnAccent)
                    .padding(.horizontal, 10)
            }
        }
        .padding(.top, 8)
        .padding(.horizontal, 8)
        .padding(.bottom, caption == nil ? 8 : 12)
        .background(RoundedRectangle(cornerRadius: 26, style: .continuous).fill(Color.tdPaper))
        .rotationEffect(.degrees(angle))
        .shadow(color: Color.tdShadow, radius: 24, y: 16)
    }
}

/// Stand-in for a photo that does not exist yet (no camera in this flow yet).
struct TDPhotoPlaceholder: View {
    let label: LocalizedStringKey

    var body: some View {
        ZStack {
            Color.tdSurfaceRaised
            Text(label)
                .font(.tdBody(12))
                .foregroundStyle(Color.tdTextMuted)
                .multilineTextAlignment(.center)
                .padding(8)
        }
        .accessibilityHidden(true)
    }
}

#Preview {
    TDPolaroid(caption: "kamu, sabtu malam") {
        TDPhotoPlaceholder(label: "Selfie kamu")
            .frame(width: 220, height: 260)
    }
    .padding(40)
    .background(Color.tdBackground)
}
