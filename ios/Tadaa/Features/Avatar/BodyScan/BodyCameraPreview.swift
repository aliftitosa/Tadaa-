import SwiftUI

/// Live camera image, mirrored like a selfie, with the guide drawn on top of it. Drawn as plain images, so it
/// does not need a second RealityKit view next to the avatar (an `ARView` here showed a black screen).
struct BodyCameraPreview<Guide: View>: View {

    let image: CGImage?
    @ViewBuilder let guide: Guide

    var body: some View {
        Color.tdInk
            .overlay(alignment: .top) {
                if let image {
                    Image(decorative: image, scale: 1)
                        .resizable()
                        .scaleEffect(x: -1)
                        .aspectRatio(CGFloat(image.width) / CGFloat(image.height), contentMode: .fit)  // keeps the feet
                        .overlay { guide }
                        .clipped()
                        .padding(.top, 104)         // below the close button, above the instructions
                }
            }
    }
}
