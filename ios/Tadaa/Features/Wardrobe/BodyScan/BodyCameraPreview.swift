import SwiftUI

/// Live image of the back camera. Drawn as plain images, like the Studio preview, so it does not need
/// a second RealityKit view next to the avatar (an `ARView` here showed a black screen).
struct BodyCameraPreview: View {

    let model: BodyScanViewModel

    var body: some View {
        Color.tdInk
            .overlay {
                if let image = model.preview {
                    Image(decorative: image, scale: 1)
                        .resizable()
                        .scaledToFill()
                }
            }
            .clipped()
            .task { await model.runPreview() }
    }
}
