import AVFoundation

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
    func configure() throws {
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
            if connection.isVideoRotationAngleSupported(90) {
                connection.videoRotationAngle = 90
            }
            if connection.isVideoMirroringSupported {
                connection.automaticallyAdjustsVideoMirroring = false
                connection.isVideoMirrored = true
            }
        }
        isConfigured = true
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
