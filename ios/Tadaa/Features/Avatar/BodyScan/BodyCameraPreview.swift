import SwiftUI

/// Live camera image with the guide drawn on top of it. ARKit's front camera already delivers a mirror image, so it is
/// shown as it comes: move to the left, and you move to the left on the screen too. Drawn as plain images, so it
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
                        .aspectRatio(CGFloat(image.width) / CGFloat(image.height), contentMode: .fit)  // keeps the feet
                        .overlay { guide }
                        .clipped()
                        .padding(.top, 104)         // below the close button, above the instructions
                }
            }
    }
}
