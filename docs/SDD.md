# Tadaa — SDD

Dec 29, 2026 · @Alif Tito · versi 2

Dokumen teknis untuk `docs/PRD.md` versi 2. Desain Studio AR makeup (F3) dihapus dan masih ada di riwayat git.

## Keputusan teknis utama

| Keputusan | Pilihan | Alasan |
| --- | --- | --- |
| Bahasa dan UI | Swift 5 mode, SwiftUI, iOS 26, `@Observable`, main actor secara default | Setting project saat ini |
| Tampilan 3D | RealityKit, blend shape | Jalan di device, mendukung USDZ |
| Kamera scan | ARKit face tracking, kamera depan | Jarak dan bentuk muka terukur; user bisa scan sendirian |
| Ukuran badan | Core ML dari siluet, lalu fitting ke avatar | Tanpa input user |
| Badan dan baju dasar | Anny + `ml/scripts/garments.py` | Apache 2.0 / CC0 |
| Badan realistis, tulang, gerakan | MHR (Meta) + `ml/scripts/body.py` | Apache 2.0; dibuat dari scan orang asli, sendinya melentur wajar |
| Rambut, mata, alis | MakeHuman system assets + `ml/scripts/looks.py` | CC0 |
| Saran acara | Foundation Models + aturan cadangan | Di device, gratis |
| Penyimpanan | UserDefaults untuk avatar; SwiftData untuk barang dan outfit | Tanpa server |

App tidak terikat ke satu sumber badan. Semua file 3D cukup memakai nama blend shape yang sama, jadi sumbernya bisa diganti.

## Arsitektur

```
Features (SwiftUI)   Avatar F2 · Lemari F8–F9 · Beranda F10 · Kulit F7
        │
        ▼
Core                 AvatarStore ─ AvatarRig, AvatarFitter, BodyScan
                     Advisor · SkinAnalysis · FaceAnalysis · Camera · DesignSystem
        │
        ▼
Framework Apple      RealityKit · ARKit · Vision · Core ML · Foundation Models · SwiftData
```

`AvatarStore` dibuat sekali di `TadaaApp` dan dibagikan lewat `.environment`. Tab Avatar mengubah orangnya, tab Lemari mengubah bajunya, dan keduanya menampilkan `AvatarRig` yang sama.

## Struktur folder dan migrasi

```
ios/Tadaa/
├── App/                 TadaaApp, AppRouter, tab
├── Features/
│   ├── Onboarding/      F1
│   ├── Avatar/          F2, termasuk BodyScan/
│   ├── Wardrobe/        F8, F9, termasuk ItemScan/
│   ├── Home/            F10
│   ├── SkinCheck/       F7
│   ├── Profile/
│   └── Splash/
├── Core/
│   ├── Avatar/          AvatarStore, rig, fitting, BodyScan/, Wardrobe/ (barang hasil scan)
│   ├── FaceAnalysis/    pemisahan rambut, kulit, alis di foto muka
│   ├── Camera/
│   ├── SkinAnalysis/
│   ├── Advisor/
│   └── DesignSystem/
└── Resources/           Avatar/, MLModels/, Fonts/, Voice/ (rekaman panduan scan)
```

Di sebelahnya ada `ios/Packages/TadaaCloth/`: simulasi kain sebagai package lokal buatan sendiri, tanpa dependency luar. Alasannya satu: hitungannya harus tetap dioptimasi (`-O`) waktu app di-build mode Debug, kalau tidak, satu baju butuh bermenit-menit. Isinya Swift murni tanpa RealityKit, jadi bisa dites di mana saja (`swift test`).

`Reveal/` (F4, F5), `Story/` (F6), dan `Persistence/` dibuat saat fiturnya dikerjakan.

## Avatar dari scan (F2)

1. **Muka.** Sepuluh tampilan: depan, ke tiap sisi 25–50° (pipi, hidung) dan sejauh mungkin di atas 60° (telinga, leher, bentuk kepala), dongak (bawah dagu), nunduk (ubun-ubun), dekat sekitar 25 cm (iris, tekstur kulit), merem (kelopak), dan HP dibawa ke belakang kepala (rambut belakang). Tiga yang terakhir tambahan: dilewat setelah 30 detik. Selama tahap ini posisi HP ikut dilacak (`isWorldTrackingEnabled`), supaya foto belakang bisa disejajarkan dengan muka; di tahap badan dimatikan. Foto badan tahap belakang jadi cadangan. Tiap tampilan menyimpan foto utuh dan gambar kedalaman TrueDepth. Saat menyamping ARKit bisa kehilangan muka; foto tetap diambil kalau tengokan terakhirnya sudah lewat 45°. Tiap tampilan diambil setelah pas selama sekitar 0,8 detik. Hasilnya 1.220 titik ARKit dan foto-foto kepala, hanya di memori. Garis panduannya digambar `ScanGuide`; garis badannya dibuat `ml/scripts/turn_guide.py`.
2. **Badan.** Empat foto (depan, kanan, belakang, kiri) jadi siluet, lalu `BodySilhouetteMeasurer` menebak ukuran.
3. **Fitting.** `AvatarFitter` mencari bentuk avatar yang ukurannya sama dan garis sampingnya cocok.
   Penggantinya sedang dibuat di notebook 22 (`shape.py`): satu orang di MHR harus cocok ke keempat foto sekaligus, yaitu garis tepinya, kedalaman TrueDepth, letak sendi dan telinga, dan tingginya. Bentuk dan postur sama di semua foto, tangan dan kaki boleh bergerak sedikit. Jadi buncit, bungkuk, bidang dada, dan bentuk pinggul ikut terbaca, bukan cuma 13 ukuran. Yang tidak ada di MHR ditambah sebagai geseran halus di permukaan (`Person.own`). Celana longgar tidak dihitung sebagai badan.
4. **Warna.** `BodyColors` membaca kulit dan rambut dari foto depan.
5. **Kepala** (notebook 13 dan 14). Gambar kedalaman tiap tampilan disejajarkan dan digabung jadi satu permukaan, bagian yang tidak terlihat dan leher diisi dari avatar, lalu kepala disambung ke badan.

Kepala dibuat per komponen, lalu digabung: tiap komponen punya data, model, dan pemeriksaan sendiri.

| Komponen | Data dari scan | Cara membuat |
| --- | --- | --- |
| Muka | semua tampilan depan dan samping | permukaan dari TrueDepth. Kulit: kepala dikupas jadi gambar 4096 x 6144 berisi warna, kilap dan normal map, detailnya dari foto yang paling jelas (`skin.py`, notebook 17) |
| Mata | dekat | bola mata 3D, warna iris dari foto, kelopak dibuka mengikuti foto (`eyes.py`, notebook 15) |
| Kelopak | dekat, merem | dua blend shape per mata (`merem_*` dan `merem_*_tengah`): kelopak berputar mengitari bola mata sampai garis bulu mata di foto merem, warna kulitnya ikut foto itu (`eyelids.py`, notebook 18) |
| Rambut | semua foto, terutama samping jauh, nunduk, belakang | helai per helai: arah rambut dibaca dari foto, dijadikan medan arah 3D, lalu helai tumbuh dari kulit kepala (`hair.py`, notebook 16). Baru dicoba untuk rambut pendek |
| Alis dan kumis | dekat | helai per helai: letak, lebat dan arahnya dari foto dekat, gambar lamanya dihapus dari tekstur kulit (`brows.py`, notebook 19) |
| Telinga | samping jauh | telinga anatomis avatar ditarik sampai peta lekukannya cocok dengan terang-gelap di foto, lalu dijahit ke kepala dan dilukis dari foto itu (`ears.py`, notebook 20) |
| Leher | depan, samping, dongak | kepala, leher dan dada atas jadi satu permukaan rapat, ditarik ke depth tiap pose (Poisson); tekstur halusnya meneruskan pola kulit pipi (`neck.py`, notebook 17) |
| Badan, tangan, kaki | empat foto badan (ukuran), warna leher, tekstur pipi | badan avatar dicocokkan ke MHR, lalu dipindah ke pose santai lewat kerangka tulang. Jari kaki dibentuk sendiri. Tekstur 4096 x 6144: warna dari melanin dan darah, plus kuku, lipatan, urat, bulu halus. Kepala hasil scan ditempel dan warnanya disamakan di tepinya (`body.py`, notebook 21) |

Mengurangi hasil yang meleset, dari yang paling dulu dikerjakan:

- Kamera depan lewat ARKit mengirim gambar cermin, dan ruang 3D-nya ikut tercermin. Preview menampilkannya apa adanya; di notebook dan di avatar kiri dan kanan dibalik lagi (`shape.read_scan`).
- Arah badan disebut lewat bahu yang dekat HP, bukan "putar ke kiri", dan dicek dengan Vision: foto dari sisi yang salah ditolak.
- Ambil beberapa bacaan dan pakai nilai tengahnya. Kalau bacaannya saling bertentangan, minta ulang bagian itu saja.
- Pakai tinggi yang pernah dikoreksi. Berikutnya, tawarkan tinggi dari app Kesehatan (HealthKit).
- Gaya rambut dari model sendiri, dengan mask rambut dari `FaceAnalysis` sebagai input.
- "Kurang mirip?" tetap ada, tapi hanya untuk tinggi, rambut, dan warna.

### Avatar asli di iPhone

Avatar dari notebook dipindah ke app dalam tiga tahap:

1. **Tampil.** Notebook 27 (`phone.py`) menyimpan avatar jadi satu `avatar_iphone.usdz` sekitar 60 MB, 1,5 juta segitiga. Rambut 100 ribu helai jadi 26 ribu pita yang lebih lebar, kulit kepala di bawahnya digelapkan, dan relief kulit jadi normal map. Di build DEBUG filenya dipilih lewat `TwinImportRow`, disimpan di `Application Support/Avatar/`, dan ditampilkan `TwinAvatar` dengan lampu studio (`AvatarStudio`). Selama file ini ada, avatar lama (`AvatarRig`) disembunyikan.
2. **Berpakaian.** Simulasi kain (`cloth.py`) ditulis ulang untuk iPhone, supaya barang di Lemari bisa langsung dipakai.
3. **Dibuat di iPhone.** Badan, muka, dan rambut dihitung dari scan tanpa Mac.

iOS 27 membawa simulasi kain, tembus cahaya kulit, dan shader rambut di RealityKit ([WWDC26](https://developer.apple.com/videos/play/wwdc2026/279/)). Target sekarang masih iOS 26, jadi fitur itu dicoba setelah tahap 1 terbukti lancar.

## Tadaa! dan Foundation Models (F4)

> Belum disesuaikan: contoh tipe di bawah masih berisi shade makeup. Isinya diganti menjadi daftar barang outfit saat F4 dikerjakan. Pola advisor dan aturan cadangannya tetap.

Saat tombol Tadaa! ditekan, look diringkas menjadi data teks lalu dikirim ke `LookAdvisor`. Advisor mengembalikan satu struktur yang sama, baik dari Foundation Models maupun dari aturan cadangan, sehingga UI tidak perlu tahu sumbernya.

```swift
// Core/Advisor/LookAdvisor.swift
protocol LookAdvisor: Sendable {
    func verdict(for look: LookSummary) async throws -> LookVerdict
}

struct LookSummary: Sendable, Codable {
    var layers: [Layer]          // hanya layer yang aktif
    var undertone: Undertone     // .warm, .neutral, .cool dari FaceProfile
    var skinType: String?        // dari cek kulit terakhir, kalau ada
    struct Layer: Sendable, Codable {
        var category: String     // "Bibir", "Pipi", "Mata", "Base", "Alis"
        var shadeName: String    // "Bata"
        var hex: String
        var finish: String       // "matte" | "satin" | "glossy"
        var intensity: Int       // 0-100
    }
}

@Generable
enum Occasion: String, CaseIterable {
    case nongkrongCafe, kondangan, dateNight, interview, kampus, kantor, konser, photoshoot
}

@Generable
struct LookVerdict {
    @Guide(description: "Satu kalimat seru dalam bahasa Indonesia santai, maks 90 karakter, menyebut aktivitas konkret. Contoh: Wah, ini cocok banget buat nongkrong di cafe fancy bareng bestie.")
    var headline: String
    var primary: Occasion
    @Guide(description: "Acara lain yang cocok dengan sedikit penyesuaian")
    var alsoFits: OccasionFit
    @Guide(description: "Acara yang kurang pas untuk look ini")
    var notIdealFor: OccasionFit
}

@Generable
struct OccasionFit {
    var occasion: Occasion
    @Guide(description: "Saran singkat maks 40 karakter, contoh: tambahin blush dikit")
    var tweak: String
}
```

Instruksi sesi (`RecommendationPolicy.lookInstructions`):

- Kamu teman yang jujur dan suportif, bicara bahasa Indonesia santai ala Gen Z tanpa berlebihan.
- Nilai hanya look-nya (warna, intensitas, finish), tidak pernah wajah, bentuk tubuh, atau warna kulit user.
- Jangan menyebut merek produk, harga, atau istilah medis.
- `notIdealFor` dijelaskan sebagai saran, bukan larangan.

Pemilihan advisor di `AppEnvironment`: kalau `SystemLanguageModel.default.availability == .available`, pakai `FoundationModelsLookAdvisor`; selain itu pakai `RuleBasedLookAdvisor`. Batas waktu 3 detik: kalau model belum selesai, aturan cadangan dipakai dan hasil model diabaikan.

Aturan cadangan menghitung skor keberanian 0–100 dari intensitas rata-rata dan kegelapan shade Bibir dan Mata:

| Skor | Acara utama | Contoh headline |
| --- | --- | --- |
| 0–30 | kampus | Kalem dan seger, pas buat ngampus seharian. |
| 31–55 | nongkrongCafe | Wah, ini cocok banget buat nongkrong di cafe bareng bestie. |
| 56–75 | kondangan | Glowing-nya dapet, siap jadi tamu kondangan paling on point. |
| 76–100 | konser | Berani banget, cocok buat teriak-teriak di konser. |

`alsoFits` dan `notIdealFor` mengambil acara di pita skor tetangga, dengan tweak tetap per pasangan acara. Tip undertone di Studio memakai tabel aturan saja, karena harus muncul instan.

Rutinitas cek kulit (F7) memakai pola yang sama: `SkinRoutineAdvisor` dengan tipe `@Generable` yang sudah ada di SkinLens (`SkinRecommendation`), ditambah versi aturan cadangan.

Sejak WWDC26, Foundation Models juga menerima gambar sebagai input ([Apple](https://developer.apple.com/wwdc26/guides/apple-intelligence/)). MVP tetap memakai ringkasan teks karena lebih mudah diuji dan sama persis dengan input aturan cadangan.

## Cek kulit (F7)

Cek kulit memakai `SkinAnalysisService` dari SkinLens tanpa perubahan logika. Pipeline itu sudah memakai model asli: orientasi foto dibetulkan, wajah di-crop dengan Vision, YOLO11n dijalankan dengan letterbox, dan NMS ada di Swift.

Yang berubah hanya cara hasilnya ditampilkan:

- Lingkaran jerawat memakai `AcneDetectionItem.rect` yang sudah ternormalisasi terhadap foto; diameter lingkaran = sisi terpanjang kotak × 1,2.
- User bisa mengetuk lingkaran untuk menandai “bukan jerawat”. Tanda ini hanya mengubah tampilan, tidak mengubah model.
- Tingkat keparahan memakai `AcneSeverity` yang ada (kriteria Hayashi), ditampilkan dengan kata Bersih, Ringan, Sedang, Berat.
- Kalimat ringkasan dirakit dari template, bukan dari model bahasa, supaya angkanya selalu sama dengan deteksi.
- Model AgeGenderViT tidak dipakai di Tadaa. Umur dan gender tidak diperlukan oleh fitur mana pun, dan menebak gender bertentangan dengan target semua gender.

Cek kulit memakai foto dari scan wajah (F2), jadi tidak perlu membuka kamera lagi.

## Data model dan penyimpanan (F2, F5, F6, F7)

> Belum disesuaikan untuk F5: `SavedLook` akan menjadi `SavedOutfit` dengan daftar barang, bukan layer makeup.

Semua data disimpan lokal dengan SwiftData. Foto disimpan sebagai file JPEG terpisah; di database hanya tersimpan path relatifnya, supaya database tetap kecil.

```swift
@Model final class FaceProfile {
    var scannedAt: Date
    var undertone: String          // "warm" | "neutral" | "cool"
    var scanImagePath: String      // Faces/<id>/front.jpg
}

@Model final class SavedLook {
    var id: UUID
    var createdAt: Date
    var name: String               // default dari verdict.headline, bisa diedit
    var layersJSON: Data           // [LookSummary.Layer]
    var verdictJSON: Data          // LookVerdict
    var simulationImagePath: String  // Looks/<id>/gladi.jpg
    var occasionDate: Date?        // opsional, memicu pengingat
    var hariHImagePath: String?    // Looks/<id>/harih.jpg, diisi di F6
}

@Model final class SkinCheck {
    var checkedAt: Date
    var acneCount: Int
    var severity: String
    var skinType: String?
    var imagePath: String
}
```

`ImageStore` menulis file ke `Application Support/` dengan proteksi `.complete`, menandainya agar tidak ikut iCloud Backup, dan menghapus folder look saat look dihapus. Foto disimpan maksimal 1600 px di sisi terpanjang dengan kualitas JPEG 0,85.

## Story “Gladi vs Hari H” (F6)

Kartu Story menggabungkan foto simulasi dari Tadaa dengan selfie asli user di acaranya. Semua dirender di device, lalu dibagikan lewat Instagram Stories atau share sheet iOS.

**Selfie Hari H.** `HariHCameraView` membuka kamera depan dengan foto simulasi di atasnya (opacity 25%, posisi wajah disejajarkan lewat landmark) supaya user bisa meniru pose dan sudutnya. Hasilnya disimpan ke `SavedLook.hariHImagePath`.

**Pengingat.** Kalau `occasionDate` diisi, `ReminderScheduler` menjadwalkan `UNCalendarNotificationTrigger` jam 10.00 di hari itu: “Udah siap? Ambil selfie Hari H-mu biar bisa dibandingin.” Notifikasi membuka deep link `tadaa://look/<id>/harih`. Izin notifikasi baru diminta saat user pertama kali mengisi tanggal acara.

**Kartu.** `StoryCardRenderer` memakai `ImageRenderer` pada view SwiftUI berukuran 1080×1920. Layout mengikuti layar Story di canvas desain:

- Dua foto polaroid miring: “Gladi di Tadaa” dan “Hari H”, masing-masing dengan label tanggal
- Headline dari `LookVerdict`
- Wordmark Tadaa kecil di bawah
- Kalau belum ada foto Hari H: satu polaroid dengan stiker “Gladi dulu”

**Berbagi.** Berbagi langsung ke Instagram Stories membutuhkan Facebook App ID sejak Januari 2023 ([Meta](https://developers.facebook.com/documentation/instagram-platform/sharing-to-stories)). `StorySharer` mengikuti langkah dari dokumentasi itu:

1. Cek `canOpenURL("instagram-stories://share")`; skema ini didaftarkan di `LSApplicationQueriesSchemes` pada Info.plist.
2. Taruh PNG kartu di pasteboard dengan kunci `com.instagram.sharedSticker.backgroundImage`, plus App ID, dengan masa berlaku 5 menit.
3. Buka `instagram-stories://share?source_application=<APP_ID>`.
4. Kalau Instagram tidak terpasang atau App ID belum ada, buka `ShareLink` dengan gambar yang sama.

App ID disimpan di `Config.xcconfig`, yang masuk `.gitignore`. Repo hanya berisi `Config.example.xcconfig`.

## Lemari dan barang dari foto (F8, F9)

Baju bawaan dibuat `ml/scripts/garments.py` dari empat pengaturan: jenis, potongan, panjang, dan ukuran. Tiap file USDZ punya blend shape yang sama dengan avatar, jadi otomatis mengikuti badan dan postur.

Barang user dibagi dua, karena kain dan benda kaku butuh cara berbeda:

| | Kain: kaos, sweater, kemeja, jaket, rompi, celana | Benda kaku: sepatu, kacamata, jam, topi, tas |
| --- | --- | --- |
| Diambil dengan | Foto dari atas, digelar di lantai, depan dan (opsional) belakang | Scan muter dengan Object Capture, butuh iPhone dengan LiDAR |
| Ukuran asli | ARKit tahu letak lantai, jadi foto diluruskan ke 0,5 mm per piksel (`FloorCamera`) | Modelnya sudah dalam meter |
| Bentuk | Pola jahitan dari ukuran itu, dijahit, lalu dijatuhkan ke badan user dengan simulasi kain (`cloth.py`) | Tidak ditekuk dan tidak diubah ukurannya (`things.py`) |
| Tampilan | Foto aslinya dibengkokkan ke tiap potong pola (`item.prints`) | Tekstur dari scan |
| Pas atau tidak | Selisih ukuran baju dan badan, plus peta tarikan kain | Panjang dalam sepatu lawan panjang kaki |

Urutan untuk kain: foto lurus dan berskala → Vision memisahkan baju dari lantai → `ItemRecognizer` mengenali jenisnya → titik sudut jahitan dicari dari garis tepi (`item.mark`) → ukuran dalam cm → pola → simulasi → foto jadi kain.

Tiap barang disimpan di `Application Support/Lemari/<id>/`: `barang.json`, foto dan maskernya, atau `model.usdz`. Nama kunci di `barang.json` sama dengan yang dibaca `ml/scripts/item.py`. Tidak ada yang dikirim ke jaringan.

**Kepala yang rata** (`calm.py`, notebook 27). Sensor TrueDepth meninggalkan gelombang 1–2 cm di permukaan, yang baru kelihatan di bawah satu lampu keras seperti di iPhone. `calm.head` menghaluskan pipi, dahi, rahang, dan leher, menjaga mata, hidung, dan bibir, dan mengganti lipatan kuping dengan kuping yang rapi dalam ukuran dan letak aslinya. Rambut, alis, dan bulu mata ikut bergeser.

**Ukuran kepala dan leher** (`proportion.py`, dipanggil `calm.head`). Saat dipasang ke badan contoh, kepala ikut membesar 5,8%, sedangkan leher dari foto dekat terlalu kurus. Keduanya diukur ulang: kepala dari scan TrueDepth jarak dekat, lebar leher dari foto badan tampak depan. Anggukan kepala dari foto badan nggak dipakai, jadi avatar selalu menatap lurus.

**Kenali jenis barang** (`kinds.py`, notebook 28). `ItemKindClassifier` adalah EfficientNet-B0 (lisensi bebas) yang bagian atasnya dilatih ulang dengan clothing-dataset (CC0, 5.074 foto baju di rumah orang). Label yang meragukan boleh punya lebih dari satu jawaban. Foto belajar dan foto ujian dipisah per pemotret. Kalau yakinnya di bawah 60%, app menampilkan tiga tebakan teratas dan user yang memilih. Kacamata, jam, dan tas belum dikenali, jadi dipilih dari menu. Kalau modelnya tidak ada di build, app selalu bertanya.

**Simulasi kain** (`cloth.py`, notebook 24). Kain punya berat, melar, dan kaku sesuai bahannya, memakai projective dynamics dan quadratic bending. Badan mulai dengan tangan terbuka lalu turun ke pose santai selama kain jatuh. Baju luar merasakan baju dalam sebagai badan yang sedikit lebih tebal (`dressed`), karena yang di luar menekan lipatan di dalamnya.

**Warna** (`colours.py`, notebook 25). Lampu mewarnai foto. Kertas A4 putih di samping baju (`PaperFinder`) memberi tahu seberapa banyak, jadi warna lampu bisa dibuang. Kulit harus dikoreksi dengan cara yang sama sebelum dibandingkan. Nilai cocok memakai beda terang, hubungan arah warna, dan jarak ke warna kulit; ini patokan dari riset, bukan aturan, dan selalu disertai alasannya.

Batas yang diketahui: jahitan bahu tidak kelihatan di garis tepi, jadi letaknya bisa meleset sekitar 2,5 cm; tudung dan kerah lipat belum dibentuk; kain tidak bertabrakan dengan dirinya sendiri; Object Capture dilaporkan gagal di iPhone 17 Pro dengan iOS 26. Benda kaku (sepatu, kacamata, jam) masih dipasang di notebook, belum di app.

**Di iPhone** (F8). `TadaaCloth` adalah terjemahan Swift dari `cloth.py` dan `item.py`; pola dan titik awalnya identik, hasil jatuhnya berbeda median 0,4–1 cm dari versi Python. Alurnya:

1. `phone.pack` (notebook 27) menulis `avatar.tadaa`: `avatar.usdz` dengan badan utuh berdalaman polos, badan yang dirasakan kain (9 pose, sendi, bagian badan, bentuk sepatu), ukuran badan, dan barang awal.
2. `TwinAvatar` menyimpan dan membukanya. `FittingBody` adalah badan untuk kain, `SkinPart` adalah kulit yang digambar.
3. User mengetuk barang di Lemari → `AvatarStore.toggle` → `FittingRoom.dress`, jauh dari main actor: foto → sudut jahitan → ukuran → pola → jatuh → permukaan tebal dengan foto sebagai kain.
4. `ClothModel` membuat mesh dan teksturnya. Kulit yang tertutup baju tidak digambar.
5. `FallenClothes` mengingat letak kain per urutan pakaian di folder Caches, jadi outfit yang sama tidak dihitung ulang, dan jaket di atas kaos yang sudah pernah dipakai cukup menghitung jaketnya.

Yang dipakai maksimal satu bawahan, satu atasan, dan satu luaran. Pilihan baru membatalkan hitungan yang sedang jalan. Kalau hasil jatuhnya berubah karena kodenya berubah, naikkan `Dressing.version`.

Posisi tulang untuk memotong baju diambil dari `bone_poses`, bukan `rest_bone_heads`, karena titik nolnya berbeda dari `vertices`. Topologi `smplx` tidak dipakai karena lisensinya non-komersial.

## Inspirasi (F10)

Gambar masuk lewat Share Extension atau dipilih dari Foto. App mendeteksi barang di gambar, lalu membandingkan ciri tiap barang (embedding) dengan barang di lemari. Tidak ada scraping dan tidak ada login ke platform lain.

## Design token ke SwiftUI

Semua warna, font, dan radius diambil dari `Core/DesignSystem`. Hex di dalam view tidak boleh dipakai, supaya perubahan desain cukup diubah di satu tempat.

| Token | Nilai | Dipakai untuk |
| --- | --- | --- |
| `ink` | #141116 | Latar utama |
| `surface` | #211C25 | Kartu, panel, tab bar |
| `surfaceRaised` | #2C2632 | Slot foto, kartu di atas surface |
| `text` | #F7F3FA | Teks utama |
| `textMuted` | #B7ADC0 | Teks sekunder (kontras 8:1 di atas ink) |
| `lilac` | #C7B3FF | Tombol utama, tab aktif, cincin shade terpilih |
| `lime` | #D9F56B | Khusus momen Tadaa!, stiker, dan sorotan jerawat |
| `onAccent` | #1B1420 | Teks di atas lilac dan lime |

```swift
// Core/DesignSystem/Tadaa+Theme.swift
extension Color {
    static let tdInk = Color(hex: 0x141116)
    static let tdSurface = Color(hex: 0x211C25)
    static let tdLilac = Color(hex: 0xC7B3FF)
    static let tdLime = Color(hex: 0xD9F56B)
    // dst. sesuai tabel
}

extension Font {
    static func tdDisplay(_ size: CGFloat) -> Font {
        .custom("BricolageGrotesque-CondensedExtraBold", size: size, relativeTo: .largeTitle)
    }
    static func tdBody(_ size: CGFloat = 16, weight: Font.Weight = .regular) -> Font {
        .custom("BricolageGrotesque-Regular", size: size, relativeTo: .body).weight(weight)
    }
}
```

Font Bricolage Grotesque berlisensi SIL Open Font License dan di-bundle di `Resources/Fonts` dari paket statis Google Fonts. Nama PostScript-nya dicek setelah file ditambahkan.

Komponen dasar yang dibuat di hari ke-1: `TDPrimaryButton` (lilac, tinggi 56–60), `TDTadaaButton` (lime), `TDSticker` (teks miring 4–9°), `TDPolaroid` (bingkai putih 8 pt, radius 26, rotasi −4 sampai 4°), dan `TDTabBar`. Radius: tombol 999, kartu 28–32, slot foto 18–22. Jarak antar elemen kelipatan 4.

## Aturan untuk AI coding assistant

Aturannya ada di `CLAUDE.md` di root repo, supaya hanya ada satu versi.

### Definisi selesai

Sebuah fitur dianggap selesai kalau:

- [ ] Semua acceptance criteria-nya di PRD tercentang di iPhone asli
- [ ] Unit test untuk logika non-UI lulus: decoding YOLO, `LetterboxTransform`, skor keberanian aturan cadangan, dan `StoryCardRenderer` menghasilkan 1080×1920
- [ ] Jalan di satu device tanpa Apple Intelligence, memakai aturan cadangan
- [ ] VoiceOver bisa membaca semua tombol di layarnya
- [ ] Tidak ada warning concurrency Swift 6 baru
