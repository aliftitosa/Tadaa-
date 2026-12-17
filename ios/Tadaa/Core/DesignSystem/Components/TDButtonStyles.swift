import SwiftUI

/// Lilac pill: the main action on a screen (TDPrimaryButton in the SDD).
struct TDPrimaryButtonStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.tdBody(17, weight: .bold))
            .foregroundStyle(Color.tdOnAccent)
            .padding(.horizontal, 24)
            .frame(maxWidth: .infinity, minHeight: 58)
            .background(Capsule().fill(Color.tdLilac))
            .opacity(configuration.isPressed ? 0.85 : 1)
    }
}

/// Lime pill reserved for the Tadaa! moment (TDTadaaButton in the SDD).
struct TDTadaaButtonStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.tdDisplay(26, relativeTo: .title))
            .foregroundStyle(Color.tdOnAccent)
            .padding(.horizontal, 30)
            .frame(minHeight: 64)
            .background(Capsule().fill(Color.tdLime))
            .opacity(configuration.isPressed ? 0.85 : 1)
    }
}

/// Outlined pill for secondary actions.
struct TDSecondaryButtonStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.tdBody(16, weight: .semiBold))
            .foregroundStyle(Color.tdText)
            .padding(.horizontal, 20)
            .frame(minHeight: 56)
            .background(Capsule().stroke(Color.tdHairline, lineWidth: 1))
            .contentShape(Capsule())
            .opacity(configuration.isPressed ? 0.7 : 1)
    }
}

extension ButtonStyle where Self == TDPrimaryButtonStyle {
    static var tdPrimary: TDPrimaryButtonStyle { TDPrimaryButtonStyle() }
}

extension ButtonStyle where Self == TDTadaaButtonStyle {
    static var tdTadaa: TDTadaaButtonStyle { TDTadaaButtonStyle() }
}

extension ButtonStyle where Self == TDSecondaryButtonStyle {
    static var tdSecondary: TDSecondaryButtonStyle { TDSecondaryButtonStyle() }
}
