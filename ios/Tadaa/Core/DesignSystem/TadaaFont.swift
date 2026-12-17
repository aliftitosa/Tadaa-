import SwiftUI
import CoreText

/// Bricolage Grotesque (SIL Open Font License, see Resources/Fonts/OFL.txt).
/// Static instances cut from the variable font, so names below are their PostScript names.
enum TadaaFont {

    enum Weight {
        case regular, semiBold, bold

        var postScriptName: String {
            switch self {
            case .regular: "BricolageGrotesque-Regular"
            case .semiBold: "BricolageGrotesque-SemiBold"
            case .bold: "BricolageGrotesque-Bold"
            }
        }
    }

    /// Condensed ExtraBold, for headlines and the Tadaa! button.
    static let display = "BricolageGrotesque-CondensedExtraBold"

    /// Registers the bundled fonts for this process. Call once at launch;
    /// this avoids maintaining a UIAppFonts list in Info.plist.
    static func registerAll() {
        let names = [display, Weight.regular.postScriptName, Weight.semiBold.postScriptName, Weight.bold.postScriptName]
        for name in names {
            guard let url = Bundle.main.url(forResource: name, withExtension: "ttf") else {
                assertionFailure("Missing font file \(name).ttf in the app bundle")
                continue
            }
            CTFontManagerRegisterFontsForURL(url as CFURL, .process, nil)
        }
    }
}

extension Font {
    /// Condensed headline type. Scales with Dynamic Type relative to `style`.
    static func tdDisplay(_ size: CGFloat, relativeTo style: Font.TextStyle = .largeTitle) -> Font {
        .custom(TadaaFont.display, size: size, relativeTo: style)
    }

    /// Body and UI type. Scales with Dynamic Type relative to `style`.
    static func tdBody(_ size: CGFloat = 16, weight: TadaaFont.Weight = .regular, relativeTo style: Font.TextStyle = .body) -> Font {
        .custom(weight.postScriptName, size: size, relativeTo: style)
    }
}
