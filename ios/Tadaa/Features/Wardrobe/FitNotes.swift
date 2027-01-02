import SwiftUI
import TadaaCloth

/// F9 – what is worn and how it fits, per place. About the garment, never about the body.
struct FitNotes: View {

    let avatar: AvatarStore

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            if case .failed(let problem) = avatar.fitting {
                Text(problem)
                    .foregroundStyle(Color.tdText)
            } else if !avatar.canDress {
                Text("Avatar ini dari file yang lama, jadi belum bisa ganti baju. Ambil lagi file barunya dari Mac.")
            } else if avatar.worn.isEmpty {
                Text("Tap barangmu buat dipakein ke avatar.")
            }
            ForEach(avatar.worn) { item in
                if let fits = avatar.fits[item.id] {
                    Text("\(Text(item.name).bold().foregroundStyle(Color.tdText)): \(fits.map(\.note).joined(separator: ", "))")
                }
            }
        }
        .font(.tdBody(14))
        .foregroundStyle(Color.tdTextMuted)
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

private extension Fit {
    var note: String {
        let place = self.place == "pinggang_celana" ? "pinggang" : self.place
        let feel = switch self.feel {
        case .tooTight: "kesempitan"
        case .snug: "ngepas"
        case .regular: "pas"
        case .loose: "longgar"
        case .oversized: "gombrong"
        }
        let room = self.room.formatted(.number.precision(.fractionLength(0)).sign(strategy: .always(includingZero: false)))
        return "\(place) \(feel) (\(room) cm)"
    }
}
