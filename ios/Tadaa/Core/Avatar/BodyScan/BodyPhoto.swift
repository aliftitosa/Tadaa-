import CoreVideo
import simd

/// One camera image plus what ARKit knows about it. Lives in memory only and is never saved.
/// The pixel buffer is only read, so sending it to the scanner is safe.
nonisolated struct BodyPhoto: @unchecked Sendable {
    /// As the sensor delivers it: landscape, while the phone is held upright.
    let pixelBuffer: CVPixelBuffer
    let cameraTransform: simd_float4x4
    let intrinsics: simd_float3x3
    /// Height of the floor in ARKit's world, in metres.
    let floorHeight: Float
}
