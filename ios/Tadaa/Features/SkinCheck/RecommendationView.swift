import SwiftUI

struct RecommendationView: View {

    @EnvironmentObject var viewModel: SkinCheckViewModel

    var body: some View {

        VStack(spacing: 0) {

            // MARK: Header

            HStack {

                Text("Recommendations")
                    .font(.largeTitle.bold())

                Spacer()

                Image(systemName: "sparkles")
                    .font(.title2)
            }
            .padding(.horizontal, 25)
            .padding(.top, 20)

            // MARK: Content

            if viewModel.isGeneratingRecommendation {

                Spacer()

                VStack(spacing: 20) {

                    ProgressView()
                        .scaleEffect(1.2)

                    Text("Personalizing your recommendations...")
                        .font(.headline)
                        .multilineTextAlignment(.center)

                    Text(
                        "We're using your skin analysis to create recommendations for you."
                    )
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
                    .multilineTextAlignment(.center)
                    .padding(.horizontal, 30)
                }

                Spacer()

            } else if let recommendation = viewModel.recommendation {

                ScrollView {

                    VStack(
                        alignment: .leading,
                        spacing: 20
                    ) {

                        // MARK: Summary

                        VStack(
                            alignment: .leading,
                            spacing: 10
                        ) {

                            Text("Your Skin Focus")
                                .font(.title2.bold())

                            Text(recommendation.summary)
                                .font(.body)
                                .foregroundStyle(.secondary)
                        }

                        // MARK: Primary Action

                        VStack(
                            alignment: .leading,
                            spacing: 10
                        ) {

                            Label(
                                "Priority Action",
                                systemImage: "star.fill"
                            )
                            .font(.headline)

                            Text(
                                recommendation.primaryAction.title
                            )
                            .font(.title3.bold())

                            Text(
                                recommendation.primaryAction.explanation
                            )
                            .font(.body)
                            .foregroundStyle(.secondary)
                        }
                        .padding(20)
                        .frame(
                            maxWidth: .infinity,
                            alignment: .leading
                        )
                        .background(
                            RoundedRectangle(cornerRadius: 20)
                                .fill(Color.gray.opacity(0.08))
                        )

                        // MARK: Additional Actions

                        Text("Additional Actions")
                            .font(.title2.bold())

                        ForEach(
                            recommendation.additionalActions,
                            id: \.title
                        ) { action in

                            VStack(
                                alignment: .leading,
                                spacing: 8
                            ) {

                                Text(action.title)
                                    .font(.headline)

                                Text(action.explanation)
                                    .font(.body)
                                    .foregroundStyle(.secondary)
                            }
                            .frame(
                                maxWidth: .infinity,
                                alignment: .leading
                            )
                            .padding(18)
                            .background(
                                RoundedRectangle(cornerRadius: 18)
                                    .fill(
                                        Color.gray.opacity(0.08)
                                    )
                            )
                        }

                        // MARK: Scan Again

                        Button {

                            viewModel.restart()

                        } label: {

                            HStack {

                                Image(
                                    systemName:
                                        "arrow.counterclockwise"
                                )

                                Text("Scan Again")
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
                        .padding(.top, 10)
                    }
                    .padding(25)
                }

            } else {

                Spacer()

                VStack(spacing: 16) {

                    Image(systemName: "exclamationmark.triangle")
                        .font(.largeTitle)

                    Text("Unable to generate recommendations")
                        .font(.headline)

                    if let error = viewModel.errorMessage {

                        Text(error)
                            .font(.subheadline)
                            .foregroundStyle(.secondary)
                            .multilineTextAlignment(.center)
                    }

                    Button("Back to Analysis") {

                        viewModel.currentScreen = .result
                    }
                    .buttonStyle(.borderedProminent)
                }
                .padding(30)

                Spacer()
            }
        }
    }
}
