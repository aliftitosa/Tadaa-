import SwiftUI

/// Live camera image, mirrored like a selfie. Drawn as plain images, like the Studio preview, so it does not
/// need a second RealityKit view next to the avatar (an `ARView` here showed a black screen).
struct BodyCameraPreview: View {

    let image: CGImage?

    var body: some View {
        Color.tdInk
            .overlay {
                if let image {
                    Image(decorative: image, scale: 1)
                        .resizable()
                        .scaledToFit()          // never cut off the feet
                        .scaleEffect(x: -1)
                }
            }
    }
}
