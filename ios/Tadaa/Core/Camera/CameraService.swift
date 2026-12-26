@preconcurrency import AVFoundation
import UIKit

/// Front camera as an `AsyncStream` of frames. Plain AVFoundation on purpose (no ARKit, no Vision):
/// all face understanding comes from our own portable models, and this class maps 1:1 to CameraX on Android.
nonisolated final class CameraService: NSObject, @unchecked Sendable {

    let session = AVCaptureSession()
    private let output = AVCaptureVideoDataOutput()
    /// AVFoundation requires a serial dispatch queue for frame delivery and for `startRunning()`,
    /// which blocks; this is the only GCD use in the app.
    private let queue = DispatchQueue(label: "com.aliftitosa.tadaa.camera")
    private let lock = NSLock()
    private var continuation: AsyncStream<CameraFrame>.Continuation?
    private var isConfigured = false

    /// Asks for camera permission when needed. Returns `false` if the user said no.
    static func requestAccess() async -> Bool {
        switch AVCaptureDevice.authorizationStatus(for: .video) {
        case .authorized: true
        case .notDetermined: await AVCaptureDevice.requestAccess(for: .video)
        default: false
        }
    }

    /// Front camera, 1280×720 BGRA, portrait, mirrored. Safe to call more than once.
    /// `orientation` is how the phone is held right now; it is only used to work out the portrait angle.
    func configure(heldIn orientation: UIDeviceOrientation) throws {
        guard !isConfigured else { return }
        session.beginConfiguration()
        defer { session.commitConfiguration() }
        session.sessionPreset = .hd1280x720

        guard let device = AVCaptureDevice.default(.builtInWideAngleCamera, for: .video, position: .front) else {
            throw CameraError.unavailable
        }
        let input = try AVCaptureDeviceInput(device: device)
        guard session.canAddInput(input) else { throw CameraError.unavailable }
        session.addInput(input)

        output.videoSettings = [kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA]
        output.alwaysDiscardsLateVideoFrames = true
        output.setSampleBufferDelegate(self, queue: queue)
        guard session.canAddOutput(output) else { throw CameraError.unavailable }
        session.addOutput(output)

        if let connection = output.connection(with: .video) {
            if connection.isVideoMirroringSupported {
                connection.automaticallyAdjustsVideoMirroring = false
                connection.isVideoMirrored = true
            }
            // Not a fixed 90°: front cameras are mounted differently per model
            // (90° on iPhone 16 and earlier, 0° on the iPhone 17 Center Stage camera).
            let angle = Self.portraitRotationAngle(for: device, heldIn: orientation)
            if connection.isVideoRotationAngleSupported(angle) {
                connection.videoRotationAngle = angle
            }
        }
        isConfigured = true
    }

    /// The rotation that makes this camera's frames upright on a portrait screen. The app is portrait-only,
    /// so the angle stays fixed even when the phone is turned. The rotation coordinator knows how the camera
    /// is mounted, but its angle follows gravity, so we take back the part that comes from how the phone is held.
    static func portraitRotationAngle(for device: AVCaptureDevice, heldIn orientation: UIDeviceOrientation) -> CGFloat {
        let horizonAngle = AVCaptureDevice.RotationCoordinator(device: device, previewLayer: nil)
            .videoRotationAngleForHorizonLevelCapture
        // Front camera: turning the phone to landscape-left adds 90°, landscape-right takes 90° away.
        let fromHolding: CGFloat = switch orientation {
        case .landscapeLeft: 90
        case .landscapeRight: -90
        case .portraitUpsideDown: 180
        default: 0          // portrait, flat on a table or unknown: treat as portrait
        }
        let angle = (horizonAngle - fromHolding).truncatingRemainder(dividingBy: 360)
        return angle < 0 ? angle + 360 : angle
    }

    /// Newest frames only: while the pipeline is busy, older frames are dropped.
    func frames() -> AsyncStream<CameraFrame> {
        let (stream, continuation) = AsyncStream.makeStream(of: CameraFrame.self, bufferingPolicy: .bufferingNewest(1))
        lock.withLock { self.continuation = continuation }
        return stream
    }

    func start() {
        queue.async { [session] in session.startRunning() }
    }

    func stop() {
        queue.async { [session] in session.stopRunning() }
        lock.withLock {
            continuation?.finish()
            continuation = nil
        }
    }
}

extension CameraService: AVCaptureVideoDataOutputSampleBufferDelegate {
    nonisolated func captureOutput(_ output: AVCaptureOutput, didOutput sampleBuffer: CMSampleBuffer, from connection: AVCaptureConnection) {
        guard let pixelBuffer = sampleBuffer.imageBuffer else { return }
        let frame = CameraFrame(pixelBuffer: pixelBuffer, timestamp: sampleBuffer.presentationTimeStamp)
        lock.withLock { continuation }?.yield(frame)
    }
}
