/// Finds one face in a frame. Apple Vision implements it on iOS; Android would use MediaPipe.
nonisolated protocol FaceTracking: AnyObject, Sendable {
    func landmarks(in frame: CameraFrame) throws -> FaceLandmarks?
}
