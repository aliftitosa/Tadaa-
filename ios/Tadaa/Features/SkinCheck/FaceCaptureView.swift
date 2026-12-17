import SwiftUI
import Combine
import AVFoundation
import PhotosUI

struct FaceCaptureView: View {
    
    @EnvironmentObject var viewModel: SkinCheckViewModel
    @StateObject private var cameraController = CameraController()
    
    @State private var selectedItem: PhotosPickerItem?
    @State private var pickedImage: UIImage?
    @State private var isCapturing = false
    
    var body: some View {
        VStack(spacing: 20) {
            
            // MARK: Header
            VStack(spacing: 6) {
                Text("Scan Your Face")
                    .font(.system(size: 30, weight: .bold, design: .rounded))
                
                Text("Position your face inside the frame and tap Analyze Skin.")
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
                    .multilineTextAlignment(.center)
            }
            .padding(.top, 10)
            
            Spacer()
            
            // MARK: Camera / Image Frame
            ZStack {
                if let image = pickedImage {
                    // Display selected photo from library (fallback)
                    Image(uiImage: image)
                        .resizable()
                        .scaledToFill()
                        .frame(width: 300, height: 380)
                        .clipShape(RoundedRectangle(cornerRadius: 32))
                } else if cameraController.isCameraAvailable && cameraController.isSessionRunning {
                    // Live Camera Feed
                    CameraPreviewView(session: cameraController.session)
                        .frame(width: 300, height: 380)
                        .clipShape(RoundedRectangle(cornerRadius: 32))
                } else {
                    // Camera Unavailable / Simulator Placeholder
                    RoundedRectangle(cornerRadius: 32)
                        .fill(Color.gray.opacity(0.12))
                        .frame(width: 300, height: 380)
                        .overlay {
                            VStack(spacing: 12) {
                                Image(systemName: "camera.fill")
                                    .font(.system(size: 50))
                                    .foregroundStyle(.secondary)
                                Text("Camera Preview")
                                    .font(.headline)
                                    .foregroundStyle(.secondary)
                                Text("Use device or choose photo below")
                                    .font(.caption)
                                    .foregroundStyle(.tertiary)
                            }
                        }
                }
                
                // Oval Face Alignment Overlay Guide
                Ellipse()
                    .stroke(
                        LinearGradient(
                            colors: [Color.tdLilac, Color.tdLilac.opacity(0.4)],
                            startPoint: .top,
                            endPoint: .bottom
                        ),
                        style: StrokeStyle(lineWidth: 3, dash: [8, 6])
                    )
                    .frame(width: 210, height: 280)
                
                // Camera Position Flip Button
                if cameraController.isCameraAvailable && pickedImage == nil {
                    VStack {
                        HStack {
                            Spacer()
                            Button {
                                cameraController.toggleCamera()
                            } label: {
                                Image(systemName: "arrow.triangle.2.circlepath.camera")
                                    .font(.system(size: 18, weight: .bold))
                                    .foregroundStyle(.white)
                                    .padding(12)
                                    .background(Circle().fill(Color.black.opacity(0.5)))
                            }
                            .padding(14)
                        }
                        Spacer()
                    }
                    .frame(width: 300, height: 380)
                }
                
                // Clear Picked Image Button
                if pickedImage != nil {
                    VStack {
                        HStack {
                            Spacer()
                            Button {
                                pickedImage = nil
                                selectedItem = nil
                            } label: {
                                Image(systemName: "xmark.circle.fill")
                                    .font(.system(size: 22))
                                    .foregroundStyle(.white)
                                    .background(Circle().fill(Color.black.opacity(0.6)))
                            }
                            .padding(14)
                        }
                        Spacer()
                    }
                    .frame(width: 300, height: 380)
                }
            }
            .overlay(
                RoundedRectangle(cornerRadius: 32)
                    .stroke(Color.black.opacity(0.1), lineWidth: 1)
            )
            .shadow(color: .black.opacity(0.08), radius: 15, x: 0, y: 8)
            
            Spacer()
            
            // MARK: Actions
            VStack(spacing: 14) {
                
                // Primary Action: Analyze Skin
                Button {
                    handleAnalyzeSkin()
                } label: {
                    HStack(spacing: 10) {
                        if isCapturing {
                            ProgressView()
                                .tint(Color.tdOnAccent)
                        } else {
                            Image(systemName: "sparkles")
                                .font(.title3)
                            Text("Analyze Skin")
                                .font(.headline)
                        }
                    }
                    .foregroundStyle(Color.tdOnAccent)
                    .frame(maxWidth: .infinity)
                    .frame(height: 56)
                    .background(
                        LinearGradient(
                            colors: [Color.tdLilac, Color.tdLilac],
                            startPoint: .leading,
                            endPoint: .trailing
                        )
                    )
                    .clipShape(Capsule())
                    .shadow(color: Color.tdLilac.opacity(0.3), radius: 10, x: 0, y: 5)
                }
                .disabled(isCapturing)
                
                // Secondary Action: Choose from Library
                PhotosPicker(
                    selection: $selectedItem,
                    matching: .images
                ) {
                    Label("Choose Photo from Library", systemImage: "photo.on.rectangle")
                        .font(.subheadline.weight(.semibold))
                        .foregroundStyle(.secondary)
                }
                .onChange(of: selectedItem) { _, newItem in
                    Task {
                        if let data = try? await newItem?.loadTransferable(type: Data.self),
                           let image = UIImage(data: data) {
                            await MainActor.run {
                                pickedImage = image
                            }
                        }
                    }
                }
            }
            .padding(.bottom, 20)
        }
        .padding(.horizontal, 25)
        .onAppear {
            cameraController.startSession()
        }
        .onDisappear {
            cameraController.stopSession()
        }
        .alert(
            "Analysis failed",
            isPresented: Binding(
                get: { viewModel.errorMessage != nil },
                set: { if !$0 { viewModel.errorMessage = nil } }
            )
        ) {
            Button("OK", role: .cancel) {}
        } message: {
            Text(viewModel.errorMessage ?? "")
        }
    }
    
    private func handleAnalyzeSkin() {
        if let image = pickedImage {
            viewModel.analyze(image: image)
            return
        }
        guard cameraController.isCameraAvailable else {
            viewModel.errorMessage = "Camera is unavailable. Choose a photo from your library instead."
            return
        }
        isCapturing = true
        cameraController.capturePhoto { capturedImage in
            DispatchQueue.main.async {
                isCapturing = false
                if let image = capturedImage {
                    viewModel.analyze(image: image)
                } else {
                    viewModel.errorMessage = "Could not capture a photo. Please try again."
                }
            }
        }
    }
}
