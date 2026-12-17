import SwiftUI

struct ResultView: View {

    @EnvironmentObject var viewModel: SkinCheckViewModel

    var body: some View {

        ScrollView {

            VStack(spacing: 25) {

                // MARK: - Header

                VStack(spacing: 6) {

                    Text("Skin Analysis Results")
                        .font(.largeTitle.bold())

                    Text("AI Insights for Acne, Age, Gender & Skin Type")
                        .font(.subheadline)
                        .foregroundStyle(.secondary)
                }
                .padding(.top, 10)

                // MARK: - Image with Bounding Box Overlay

                if let image = viewModel.capturedImage {

                    // The overlay sits directly on the aspect-fit image, so its size equals the
                    // displayed photo and normalized boxes line up with it.
                    Image(uiImage: image)
                        .resizable()
                        .scaledToFit()
                        .clipShape(RoundedRectangle(cornerRadius: 24))
                        .overlay {
                            GeometryReader { geometry in
                                ForEach(viewModel.result?.acneDetections ?? []) { item in
                                    AcneBoundingBoxView(item: item, containerSize: geometry.size)
                                }
                            }
                        }
                        .frame(maxWidth: 320, maxHeight: 380)
                        .shadow(color: .black.opacity(0.1), radius: 10, x: 0, y: 5)
                }

                // MARK: - Results Breakdown

                if let result = viewModel.result {

                    VStack(spacing: 16) {

                        // Acne Summary Card

                        HStack(spacing: 16) {

                            ZStack {

                                Circle()
                                    .fill(
                                        severityColor(result.acneSeverity)
                                            .opacity(0.15)
                                    )
                                    .frame(width: 50, height: 50)

                                Image(systemName: "cross.case.fill")
                                    .font(.title2)
                                    .foregroundStyle(
                                        severityColor(result.acneSeverity)
                                    )
                            }

                            VStack(
                                alignment: .leading,
                                spacing: 4
                            ) {

                                Text("Acne Detections")
                                    .font(.caption)
                                    .foregroundStyle(.secondary)

                                HStack {

                                    Text("\(result.acneCount) Spots Found")
                                        .font(.title3.bold())

                                    Spacer()

                                    Text(result.acneSeverity.rawValue)
                                        .font(.subheadline.bold())
                                        .foregroundStyle(.white)
                                        .padding(.horizontal, 12)
                                        .padding(.vertical, 5)
                                        .background(
                                            Capsule()
                                                .fill(
                                                    severityColor(
                                                        result.acneSeverity
                                                    )
                                                )
                                        )
                                }
                            }
                        }
                        .padding(18)
                        .background(
                            RoundedRectangle(cornerRadius: 20)
                                .fill(Color.gray.opacity(0.08))
                        )

                        // Age, Gender, Skin Type Grid

                        LazyVGrid(
                            columns: [
                                GridItem(.flexible()),
                                GridItem(.flexible())
                            ],
                            spacing: 14
                        ) {

                            ResultMetricCard(
                                icon: "person.text.rectangle.fill",
                                iconColor: .blue,
                                title: "Age & Gender",
                                value: result.age.map { "\(Int($0)) yrs" } ?? "—",
                                subtitle: result.gender ?? "Model not bundled"
                            )

                            ResultMetricCard(
                                icon: "drop.fill",
                                iconColor: .purple,
                                title: "Skin Classification",
                                value: result.skinType ?? "—",
                                subtitle: "Skin Type"
                            )
                        }
                    }
                    .padding(.horizontal, 5)
                }

                Spacer(minLength: 10)

                // MARK: - Personalized Recommendation Button

                Button {

                    viewModel.generateRecommendation()

                } label: {

                    HStack {

                        Image(systemName: "sparkles")

                        Text("See Recommendations")
                    }
                    .font(.headline)
                    .foregroundStyle(Color.tdOnAccent)
                    .frame(maxWidth: .infinity)
                    .frame(height: 56)
                    .background(
                        Capsule()
                            .fill(Color.tdLilac)
                    )
                }
                .buttonStyle(.plain)

                // MARK: - Scan Again

                Button {

                    viewModel.restart()

                } label: {

                    HStack {

                        Image(systemName: "arrow.counterclockwise")

                        Text("Scan Again")
                    }
                    .font(.subheadline)
                    .foregroundStyle(.primary)
                }
            }
            .padding(25)
        }
    }

    // MARK: - Severity Color

    private func severityColor(_ severity: AcneSeverity) -> Color {
        switch severity {
        case .clear: return .green
        case .mild: return .yellow
        case .moderate: return .orange
        case .severe: return .red
        }
    }
}

// MARK: - Result Metric Card

struct ResultMetricCard: View {

    let icon: String
    let iconColor: Color
    let title: String
    let value: String
    let subtitle: String

    var body: some View {

        VStack(
            alignment: .leading,
            spacing: 12
        ) {

            ZStack {

                Circle()
                    .fill(iconColor.opacity(0.15))
                    .frame(width: 42, height: 42)

                Image(systemName: icon)
                    .font(.headline)
                    .foregroundStyle(iconColor)
            }

            VStack(
                alignment: .leading,
                spacing: 2
            ) {

                Text(title)
                    .font(.caption)
                    .foregroundStyle(.secondary)

                Text(value)
                    .font(.title3.bold())

                Text(subtitle)
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
        }
        .frame(
            maxWidth: .infinity,
            alignment: .leading
        )
        .padding(16)
        .background(
            RoundedRectangle(cornerRadius: 20)
                .fill(Color.gray.opacity(0.08))
        )
    }
}

// MARK: - Acne Bounding Box

struct AcneBoundingBoxView: View {

    let item: AcneDetectionItem
    let containerSize: CGSize

    var body: some View {

        let rect = item.rect

        let x = rect.origin.x * containerSize.width
        let y = rect.origin.y * containerSize.height
        let w = rect.width * containerSize.width
        let h = rect.height * containerSize.height

        let confidencePct = Int(item.confidence * 100)

        ZStack {

            RoundedRectangle(cornerRadius: 6)
                .stroke(Color.red, lineWidth: 2)
                .frame(
                    width: max(16, w),
                    height: max(16, h)
                )
                .position(
                    x: x + w / 2,
                    y: y + h / 2
                )

            Text("\(confidencePct)%")
                .font(
                    .system(
                        size: 9,
                        weight: .bold
                    )
                )
                .padding(2)
                .background(Color.red)
                .foregroundStyle(.white)
                .cornerRadius(4)
                .position(
                    x: max(
                        20,
                        min(
                            containerSize.width - 20,
                            x + w / 2
                        )
                    ),
                    y: max(
                        10,
                        y - 8
                    )
                )
        }
    }
}
