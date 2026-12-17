import SwiftUI

struct OnboardingView: View {

    @EnvironmentObject var viewModel: SkinLensViewModel

    var body: some View {

        ZStack {

            // MARK: - Background

            Color.white
                .ignoresSafeArea()

            // Soft purple gradient glow

            Circle()
                .fill(
                    LinearGradient(
                        colors: [
                            Color(red: 0.94, green: 0.91, blue: 1.0),
                            Color(red: 0.98, green: 0.97, blue: 1.0)
                        ],
                        startPoint: .topLeading,
                        endPoint: .bottomTrailing
                    )
                )
                .frame(width: 500, height: 500)
                .blur(radius: 20)
                .offset(x: 120, y: -250)

            // Bottom-left decorative shape

            Circle()
                .fill(
                    Color(red: 0.94, green: 0.92, blue: 1.0)
                )
                .frame(width: 260, height: 260)
                .blur(radius: 2)
                .offset(x: -130, y: 330)

            VStack(spacing: 0) {

                Spacer()

                // MARK: - Logo

                SkinLensLogo()
                    .frame(width: 100, height: 100)
                    .padding(.bottom, 22)

                // MARK: - Brand

                Text("SkinLens")
                    .font(
                        .system(
                            size: 36,
                            weight: .semibold,
                            design: .rounded
                        )
                    )
                    .foregroundStyle(
                        Color(red: 0.05, green: 0.10, blue: 0.22)
                    )

                // MARK: - Tagline

                VStack(spacing: 8) {

                    Text("Understand your skin,")
                        .font(.system(size: 18, weight: .regular))

                    Text("take better care.")
                        .font(.system(size: 18, weight: .regular))
                }
                .foregroundStyle(
                    Color(red: 0.43, green: 0.42, blue: 0.60)
                )
                .multilineTextAlignment(.center)
                .padding(.top, 18)

                Spacer()

                // MARK: - Get Started

                Button {

                    viewModel.start()

                } label: {

                    HStack {

                        Spacer()

                        Text("Get Started")
                            .font(
                                .system(
                                    size: 15,
                                    weight: .semibold
                                )
                            )

                        Image(systemName: "arrow.right")
                            .font(
                                .system(
                                    size: 14,
                                    weight: .semibold
                                )
                            )

                        Spacer()
                    }
                    .foregroundStyle(.white)
                    .frame(height: 56)
                    .background(
                        LinearGradient(
                            colors: [
                                Color(
                                    red: 0.38,
                                    green: 0.32,
                                    blue: 0.82
                                ),
                                Color(
                                    red: 0.43,
                                    green: 0.35,
                                    blue: 0.84
                                )
                            ],
                            startPoint: .leading,
                            endPoint: .trailing
                        )
                    )
                    .clipShape(Capsule())
                    .shadow(
                        color: Color.purple.opacity(0.20),
                        radius: 12,
                        x: 0,
                        y: 6
                    )
                }
                .padding(.horizontal, 24)

                // MARK: - Existing Account

                Button {

                    // TODO:
                    // Add login flow later

                } label: {

                    Text("")
                        .font(
                            .system(
                                size: 14,
                                weight: .semibold
                            )
                        )
                        .foregroundStyle(
                            Color(
                                red: 0.42,
                                green: 0.35,
                                blue: 0.78
                            )
                        )
                }
                .padding(.top, 20)
                .padding(.bottom, 34)
            }
        }
    }
}


// MARK: - SkinLens Logo

struct SkinLensLogo: View {

    private let purple = Color(
        red: 0.43,
        green: 0.34,
        blue: 0.88
    )

    var body: some View {

        ZStack {

            // Top petal

            PetalShape()
                .stroke(
                    purple,
                    style: StrokeStyle(
                        lineWidth: 3.5,
                        lineCap: .round,
                        lineJoin: .round
                    )
                )
                .frame(
                    width: 38,
                    height: 58
                )
                .offset(y: -20)

            // Bottom-left petal

            PetalShape()
                .stroke(
                    purple,
                    style: StrokeStyle(
                        lineWidth: 3.5,
                        lineCap: .round,
                        lineJoin: .round
                    )
                )
                .frame(
                    width: 48,
                    height: 42
                )
                .rotationEffect(.degrees(-58))
                .offset(
                    x: -19,
                    y: 17
                )

            // Bottom-right petal

            PetalShape()
                .stroke(
                    purple,
                    style: StrokeStyle(
                        lineWidth: 3.5,
                        lineCap: .round,
                        lineJoin: .round
                    )
                )
                .frame(
                    width: 48,
                    height: 42
                )
                .rotationEffect(.degrees(58))
                .offset(
                    x: 19,
                    y: 17
                )
        }
    }
}


// MARK: - Petal Shape

struct PetalShape: Shape {

    func path(
        in rect: CGRect
    ) -> Path {

        var path = Path()

        let centerX = rect.midX
        let top = rect.minY
        let bottom = rect.maxY
        let left = rect.minX
        let right = rect.maxX

        path.move(
            to: CGPoint(
                x: centerX,
                y: top
            )
        )

        path.addCurve(
            to: CGPoint(
                x: right,
                y: rect.midY
            ),
            control1: CGPoint(
                x: right,
                y: top + rect.height * 0.15
            ),
            control2: CGPoint(
                x: right,
                y: top + rect.height * 0.38
            )
        )

        path.addCurve(
            to: CGPoint(
                x: centerX,
                y: bottom
            ),
            control1: CGPoint(
                x: right,
                y: bottom - rect.height * 0.15
            ),
            control2: CGPoint(
                x: centerX + rect.width * 0.20,
                y: bottom
            )
        )

        path.addCurve(
            to: CGPoint(
                x: left,
                y: rect.midY
            ),
            control1: CGPoint(
                x: centerX - rect.width * 0.20,
                y: bottom
            ),
            control2: CGPoint(
                x: left,
                y: bottom - rect.height * 0.15
            )
        )

        path.addCurve(
            to: CGPoint(
                x: centerX,
                y: top
            ),
            control1: CGPoint(
                x: left,
                y: top + rect.height * 0.38
            ),
            control2: CGPoint(
                x: left,
                y: top + rect.height * 0.15
            )
        )

        return path
    }
}
