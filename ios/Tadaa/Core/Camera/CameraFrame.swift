import CoreMedia
import CoreVideo

/// One camera frame, already rotated to portrait and mirrored like a selfie.
/// `CVPixelBuffer` is not `Sendable`; a frame is handed from the capture queue to the pipeline once
/// and never mutated, so the wrapper is safe to send.
nonisolated struct CameraFrame: @unchecked Sendable {
    let pixelBuffer: CVPixelBuffer
    let timestamp: CMTime
}
