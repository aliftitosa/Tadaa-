import SwiftUI

/// F3 – Studio: live lipstick on your own face.
/// Runs in demo mode (camera only) until the landmark and face parsing models are installed.
struct StudioView: View {

    @State private var model = StudioViewModel()

    var body: some View {
        VStack(spacing: 16) {
            StudioPreview(model: model)
            StudioControls(model: model)
        }
        .padding(.horizontal, 16)
        .padding(.top, 8)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .top)
        .background(Color.tdInk)
        .task { await model.start() }
        .onDisappear { model.stop() }
    }
}

#Preview {
    StudioView()
        .preferredColorScheme(.dark)
}
