import CoreImage

/// Everything that runs per frame, off the main actor:
/// landmarks → aligned crop → face parsing → lipstick → image for the preview (SDD "Pipeline Studio").
actor StudioPipeline {

    private let tracker: (any FaceTracking)?
    private let parser: (any FaceParsing)?
    private let renderer = MakeupRenderer()
    private let aligner = FaceAligner.faceParsing
    private let context = CIContext()

    init(tracker: (any FaceTracking)?, parser: (any FaceParsing)?) {
        self.tracker = tracker
        self.parser = parser
    }

    func process(_ frame: CameraFrame, look: LipLook?) -> StudioFrame? {
        let image = CIImage(cvPixelBuffer: frame.pixelBuffer)
        var output = image
        var faceFound = false

        if let tracker, let face = try? tracker.landmarks(in: frame) {
            faceFound = true
            if let parser, let look {
                let toCrop = aligner.coreImageTransform(for: face)
                let crop = image
                    .transformed(by: toCrop)
                    .cropped(to: CGRect(x: 0, y: 0, width: aligner.size, height: aligner.size))
                if let parsing = try? parser.parse(crop: crop, context: context) {
                    let lips = parsing.mask(.lips)
                        .transformed(by: toCrop.inverted())
                        .cropped(to: image.extent)
                    output = renderer.apply(look, lipsMask: lips, to: image)
                }
            }
        }

        guard let cgImage = context.createCGImage(output, from: image.extent) else { return nil }
        return StudioFrame(image: cgImage, faceFound: faceFound)
    }
}
