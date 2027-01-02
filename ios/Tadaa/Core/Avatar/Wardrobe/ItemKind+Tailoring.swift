import TadaaCloth

/// F9 – how each kind is cut and what it is made of. The same table as `KINDS` in `ml/scripts/item.py`.
nonisolated extension ItemKind {

    /// Where it goes on the body, from the inside out. One of each is worn at a time.
    nonisolated enum Slot: Int, Comparable {
        case bottom, top, outer
        static func < (one: Slot, two: Slot) -> Bool { one.rawValue < two.rawValue }
    }

    /// `nil`: the app cannot put it on the avatar yet.
    var slot: Slot? {
        switch self {
        case .trousers, .jeans, .sportswear: .bottom
        case .tshirt, .sweater, .shirt: .top
        case .jacket, .vest: .outer
        case .shoes, .glasses, .watch, .hat, .bag: nil
        }
    }

    var tailoring: (cut: Cloth.Cut, fabric: Fabric)? {
        switch self {
        case .tshirt: (.top(isOpen: false, hasSleeves: true, collar: 0), .jersey)
        case .sweater: (.top(isOpen: false, hasSleeves: true, collar: 0), .heavyJersey)
        case .shirt: (.top(isOpen: false, hasSleeves: true, collar: 4), .poplin)
        case .jacket: (.top(isOpen: true, hasSleeves: true, collar: 5), .twill)
        case .vest: (.top(isOpen: true, hasSleeves: false, collar: 0), .twill)
        case .trousers: (.trousers, .twill)
        case .jeans: (.trousers, .denim)
        case .sportswear: (.trousers, .sports)
        case .shoes, .glasses, .watch, .hat, .bag: nil
        }
    }
}
