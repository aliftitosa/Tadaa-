import SwiftUI
import UIKit

/// F9 – the user's own items in Lemari, and the way to add one.
struct ScannedItemsRow: View {

    let store: ItemStore
    let avatar: AvatarStore
    let scan: () -> Void

    var body: some View {
        TDChoiceRow(title: "Barangku") {
            Button("Scan barang", systemImage: "plus.viewfinder", action: scan)
                .font(.tdBody(15, weight: .bold))
                .foregroundStyle(Color.tdOnAccent)
                .padding(.horizontal, 16)
                .frame(height: 88)
                .background(Color.tdLilac, in: .rect(cornerRadius: 20))
                .buttonStyle(.plain)
            ForEach(store.items) { item in
                let isWorn = avatar.canDress && avatar.worn.contains { $0.id == item.id }
                Button { avatar.toggle(item) } label: { ScannedItemCard(item: item, isWorn: isWorn) }
                    .buttonStyle(.plain)
                    .disabled(!avatar.canDress || item.kind.slot == nil)
                    .accessibilityHint(isWorn ? "Lepas dari avatar" : "Pakein ke avatar")
                    .accessibilityAddTraits(isWorn ? .isSelected : [])
                    .modifier(ScannedItemMenu(item: item) {
                        avatar.takeOff(item)
                        store.remove(item)
                    })
            }
        }
    }
}

private struct ScannedItemCard: View {
    let item: ScannedItem
    let isWorn: Bool

    @State private var picture: UIImage?

    var body: some View {
        VStack(spacing: 4) {
            if let picture {
                Image(uiImage: picture)
                    .resizable()
                    .scaledToFit()
            } else {
                Image(systemName: "cube")
                    .font(.tdBody(24))
                    .foregroundStyle(Color.tdAccent)
                    .frame(maxHeight: .infinity)
            }
            Text(item.name)
                .font(.tdBody(12, weight: .semiBold))
                .foregroundStyle(Color.tdText)
        }
        .padding(8)
        .frame(width: 96, height: 88)
        .background(Color.tdSurface, in: .rect(cornerRadius: 20))
        .overlay { RoundedRectangle(cornerRadius: 20).strokeBorder(Color.tdAccent, lineWidth: isWorn ? 2 : 0) }
        .accessibilityElement(children: .combine)
        .task {
            let file = ItemStore.folder(of: item).appending(path: ItemFile.picture)
            picture = await UIImage(contentsOfFile: file.path(percentEncoded: false))?.byPreparingThumbnail(ofSize: CGSize(width: 240, height: 240))
        }
    }
}

/// Long press. Outside the button, so it also works for an item that cannot be worn yet.
private struct ScannedItemMenu: ViewModifier {
    let item: ScannedItem
    let remove: () -> Void

    #if DEBUG
    @State private var export: URL?
    #endif

    func body(content: Content) -> some View {
        content
            .contextMenu {
                #if DEBUG
                if let export { ShareLink("Kirim ke Mac (dev)", item: export) }
                #endif
                Button("Hapus", systemImage: "trash", role: .destructive, action: remove)
            }
            #if DEBUG
            .task { export = await ItemExport.write(item) }
            #endif
    }
}
