import ARKit
import RealityKit
import SwiftUI

/// Live image of the back camera. SwiftUI has no view for an existing `ARSession`, so this wraps `ARView`.
struct BodyCameraPreview: UIViewRepresentable {

    let session: ARSession

    func makeUIView(context: Context) -> ARView {
        #if targetEnvironment(simulator)
        let view = ARView(frame: .zero)     // no camera in the simulator
        #else
        let view = ARView(frame: .zero, cameraMode: .ar, automaticallyConfigureSession: false)
        view.session = session
        #endif
        view.isAccessibilityElement = false
        return view
    }

    func updateUIView(_ view: ARView, context: Context) {}
}
