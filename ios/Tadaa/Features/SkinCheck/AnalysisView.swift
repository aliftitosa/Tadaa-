import SwiftUI

struct AnalysisView: View {
    
    @EnvironmentObject var viewModel: SkinCheckViewModel
    @State private var scanOffset: CGFloat = -140
    @State private var pulseScale: CGFloat = 1.0
    
    var body: some View {
        VStack(spacing: 35) {
            Spacer()
            
            // Scanning Visualizer
            ZStack {
                Circle()
                    .stroke(Color.tdAccent.opacity(0.2), lineWidth: 15)
                    .frame(width: 260, height: 260)
                    .scaleEffect(pulseScale)
                    .onAppear {
                        withAnimation(.easeInOut(duration: 1.5).repeatForever(autoreverses: true)) {
                            pulseScale = 1.15
                        }
                    }
                
                if let image = viewModel.capturedImage {
                    Image(uiImage: image)
                        .resizable()
                        .scaledToFill()
                        .frame(width: 240, height: 240)
                        .clipShape(Circle())
                        .overlay(
                            Circle()
                                .stroke(Color.tdAccent, lineWidth: 3)
                        )
                } else {
                    Circle()
                        .fill(Color.gray.opacity(0.1))
                        .frame(width: 240, height: 240)
                }
                
                // Animated Scanning Line
                Rectangle()
                    .fill(
                        LinearGradient(
                            colors: [Color.tdAccent.opacity(0), Color.tdAccent.opacity(0.8), Color.tdAccent.opacity(0)],
                            startPoint: .top,
                            endPoint: .bottom
                        )
                    )
                    .frame(width: 240, height: 6)
                    .offset(y: scanOffset)
                    .onAppear {
                        withAnimation(.easeInOut(duration: 2.0).repeatForever(autoreverses: true)) {
                            scanOffset = 140
                        }
                    }
            }
            
            VStack(spacing: 12) {
                ProgressView()
                    .controlSize(.large)
                    .tint(Color.tdAccent)
                
                Text("Analyzing Your Skin...")
                    .font(.title2.bold())
                
                Text("Running AI models for Age, Gender, Skin Type & Acne Detection.")
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
                    .multilineTextAlignment(.center)
                    .padding(.horizontal, 30)
            }
            
            Spacer()
        }
        .padding(25)
    }
}
