import CoreImage
import CoreImage.CIFilterBuiltins

/// Blends makeup into the real skin with Core Image, so texture and light stay real.
nonisolated struct MakeupRenderer: Sendable {

    /// `lipsMask` is the lips probability in frame space (grayscale, 0…1).
    func apply(_ look: LipLook, lipsMask: CIImage, to frame: CIImage) -> CIImage {
        let color = CIImage(color: CIColor(red: look.shade.red, green: look.shade.green, blue: look.shade.blue))
            .cropped(to: frame.extent)

        let blended: CIImage?
        switch look.shade.finish {
        case .matte:
            let filter = CIFilter.multiplyBlendMode()
            filter.inputImage = color
            filter.backgroundImage = frame
            blended = filter.outputImage
        case .satin:
            let filter = CIFilter.softLightBlendMode()
            filter.inputImage = color
            filter.backgroundImage = frame
            blended = filter.outputImage
        }
        guard let blended else { return frame }

        // Feather the edge a little, then scale the mask by the chosen intensity.
        let soft = lipsMask.clampedToExtent().applyingGaussianBlur(sigma: 1.2).cropped(to: lipsMask.extent)
        let strength = CGFloat(look.intensity)
        let scale = CIFilter.colorMatrix()
        scale.inputImage = soft
        scale.rVector = CIVector(x: strength, y: 0, z: 0, w: 0)
        scale.gVector = CIVector(x: 0, y: strength, z: 0, w: 0)
        scale.bVector = CIVector(x: 0, y: 0, z: strength, w: 0)

        let mix = CIFilter.blendWithMask()
        mix.inputImage = blended
        mix.backgroundImage = frame
        mix.maskImage = scale.outputImage
        return mix.outputImage ?? frame
    }
}
