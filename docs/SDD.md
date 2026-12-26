# Tadaa — SDD (MVP)

Dec 17, 2026 · @Alif Tito

Dokumen desain teknis untuk [PRD Tadaa](https://claude.ai/artifact/R2qRaFXYopPuZ2h6yik7aj). Setiap bagian merujuk ID fitur F1–F7 dari PRD.

## Keputusan teknis utama

Makeup dirender 2D di atas frame kamera, memakai landmark wajah dari Vision dan Core Image. Cara ini dipilih karena hasilnya menyatu dengan cahaya dan tekstur kulit asli, jalan di semua iPhone iOS 26, dan kode yang sama bisa dipakai untuk mode foto cadangan.

| Keputusan | Pilihan | Alasan |
| --- | --- | --- |
| Bahasa dan UI | Swift 6, SwiftUI, iOS 26, `@Observable` | Sama dengan project SkinLens; concurrency ketat sejak awal |
| Landmark wajah | Vision `VNDetectFaceLandmarksRequest` per frame | Jalan di semua device; tidak butuh TrueDepth |
| Render makeup | Core Image: mask per area wajah + blend mode, ditampilkan lewat `MTKView` | Terlihat nyata karena warna di-blend ke kulit asli, bukan ditempel sebagai lapisan 3D |
| Mode foto cadangan | `MakeupRenderer` yang sama, input foto diam | Jalur aman kalau gate hari ke-3 gagal |
| Saran look dan rutinitas | Foundation Models dengan `@Generable` | Di device, gratis, output terstruktur |
| Cadangan AI | Aturan berbasis warna, intensitas, dan undertone | Device tanpa Apple Intelligence tetap dapat saran |
| Penyimpanan | SwiftData untuk data, file JPEG di Application Support | Tanpa server, sesuai prinsip privasi |
| Cek kulit | Pipeline Core ML SkinLens yang sudah diperbaiki | Sudah tanpa hardcode, tinggal dipindahkan |

ARKit face tracking tidak dipakai di MVP. Opsi itu dipertimbangkan lagi kalau nanti butuh mesh 3D untuk avatar.

## Arsitektur

App dibagi tiga lapisan. View di `Features/` hanya berbicara ke layanan di `Core/`, dan hanya `Core/` yang mengimpor framework Apple.

```
Fitur (SwiftUI)        Scan wajah F2 · Studio F3 · Tadaa! F4–F5 · Story F6 · Cek kulit F7
        │  memanggil lewat protokol, di luar main actor
        ▼
Layanan inti (Core)    CameraService · FaceLandmarkService · MakeupRenderer · LookAdvisor (FM atau aturan cadangan)
                       SkinAnalysisService · StoryCardRenderer · ImageStore + SwiftData · ReminderScheduler
        │  satu-satunya lapisan yang mengimpor framework
        ▼
Framework Apple        AVFoundation · Vision · Core Image · Foundation Models · Core ML · SwiftData · UserNotifications
```

`LookAdvisor` disorot karena di situlah app memilih antara Foundation Models dan aturan cadangan, tergantung device. Semua layanan disuntikkan lewat `AppEnvironment` di `.environment`, sehingga `#Preview` dan test bisa memakai versi palsu tanpa menyentuh kode produksi.

## Struktur folder dan migrasi

Project di `ios/` diganti nama menjadi Tadaa. Setiap fitur PRD punya satu folder di `Features/`, dan semua logika yang tidak bergantung pada UI ada di `Core/`.

```
ios/
├── Tadaa.xcodeproj
└── Tadaa/
    ├── App/                 TadaaApp, AppRouter, AppEnvironment
    ├── Features/
    │   ├── Onboarding/      F1
    │   ├── FaceScan/        F2
    │   ├── Home/
    │   ├── Studio/          F3
    │   ├── Reveal/          F4, F5
    │   ├── Story/           F6
    │   └── SkinCheck/       F7
    ├── Core/
    │   ├── Camera/          CameraService
    │   ├── Face/            FaceLandmarkService, FaceProfile
    │   ├── Makeup/          MakeupRenderer, MakeupLook, Palette
    │   ├── Advisor/         LookAdvisor, SkinRoutineAdvisor (+ versi aturan)
    │   ├── SkinAnalysis/    dari SkinLens Core/ML
    │   ├── Story/           StoryCardRenderer, StorySharer
    │   ├── Persistence/     model SwiftData, ImageStore
    │   └── DesignSystem/    warna, font, komponen dasar
    └── Resources/           Assets, MLModels, Palettes.json, Fonts, Localizable.xcstrings
```

Langkah migrasi di hari ke-1:

1. Rename target, scheme, dan folder `SkinLens` menjadi `Tadaa`. Bundle ID baru: `com.aliftitosa.tadaa` (usulan, ganti kalau perlu).
2. Pindahkan `Core/ML/*` SkinLens ke `Core/SkinAnalysis/` tanpa mengubah isinya.
3. Hapus layar lama SkinLens setelah layar Tadaa penggantinya jalan.
4. Setiap fitur yang didesain di canvas punya satu `View` dan satu `@Observable` model per folder; model tidak mengimpor SwiftUI kecuali untuk tipe warna.

## Pipeline Studio (F2, F3)

Setiap frame kamera melewati empat langkah dan harus selesai dalam 33 ms supaya tetap 30 fps.

1. `CameraService` mengambil frame kamera depan lewat `AVCaptureVideoDataOutput` (format BGRA, 1280×720, sudah dicerminkan).
2. `FaceLandmarkService` menjalankan `VNDetectFaceLandmarksRequest` dan mengubah titik landmark ke koordinat piksel frame. Hasilnya dihaluskan dengan rata-rata bergerak 3 frame supaya makeup tidak bergetar.
3. `MakeupRenderer` membuat mask untuk tiap area (bibir dari `outerLips` dikurangi `innerLips`, pipi dari titik pipi, kelopak dari `leftEye`/`rightEye` dan alis), lalu memberi blur tepi supaya transisinya lembut.
4. Warna tiap layer dicampur ke frame dengan blend mode sesuai finish, lalu ditampilkan di `MTKView` lewat `CIContext` yang dibuat sekali saja.

Blend mode per finish:

| Finish | Blend Core Image | Efek |
| --- | --- | --- |
| Matte | `CIMultiplyBlendMode` | Warna menyerap ke kulit, tekstur bibir tetap terlihat |
| Satin | `CISoftLightBlendMode` + sedikit multiply | Warna lembut dengan sedikit kilau |
| Glossy | Satin + highlight dari area paling terang di bibir | Kilau mengikuti cahaya asli |

Palet shade disimpan di `Resources/Palettes.json`, bukan di kode:

```json
{ "id": "lip-bata", "category": "lips", "name": "Bata", "hex": "#A8442F", "finish": "satin", "defaultIntensity": 0.6 }
```

Undertone (warm, neutral, cool) dihitung saat scan wajah (F2) dari rata-rata warna kulit pipi dan dahi dalam ruang warna Lab, lalu disimpan di `FaceProfile`. Tip di Studio memakai undertone ini.

Mode foto cadangan memakai `MakeupRenderer` yang sama: frame diganti satu foto diam, dan landmark dihitung sekali saja.

## Tadaa! dan Foundation Models (F4)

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

## Lemari 3D (F8, setelah MVP)

Baju dibuat dari template 3D yang diturunkan dari permukaan badan avatar, lalu foto baju ditempel sebagai tekstur. Cara ini dipilih karena ringan, jalan di iPhone, dan baju otomatis mengikuti bentuk badan serta pose.

| Bagian | Pilihan | Alasan |
| --- | --- | --- |
| Avatar | Anny (kode Apache 2.0, aset MakeHuman CC0), diekspor sekali dari Python | Bentuk badan diatur parameter; lisensinya bebas |
| Potong latar foto | Vision, foreground instance mask | Di device, tidak perlu model sendiri |
| Jenis baju dan landmark | Model sendiri, dilatih di notebook | Menentukan template dan posisi tekstur |
| Baju 3D | Potongan mesh badan yang digembungkan 1–2 cm | Mewarisi bobot tulang dan perubahan bentuk badan |
| Tampilan | RealityKit, blend shape dan skeletal pose | Didukung sejak iOS 18 |

Urutan kerja:

1. Avatar dengan slider badan
2. Satu kaos dari foto asli, landmark ditandai manual
3. Model jenis baju dan landmark
4. Lemari: simpan, tambah jenis baju, padukan dengan look Studio

Baju bawaan dibuat `ml/scripts/garments.py` dari empat pengaturan: jenis, potongan, panjang, dan ukuran. Tiap file USDZ punya blend shape bentuk badan yang sama dengan avatar, ditambah `ukuran_s` dan `ukuran_xl` (M = 0, L = setengah XL).

Notebook ada di `ml/notebooks/avatar/`. Posisi tulang untuk memotong baju diambil dari `bone_poses`, bukan `rest_bone_heads`, karena titik nolnya berbeda dari `vertices`. Topologi `smplx` tidak dipakai karena lisensinya non-komersial.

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

Tempel bagian ini ke instruksi project (misalnya `CLAUDE.md` di root repo) supaya setiap sesi vibe coding mengikuti PRD dan SDD yang sama.

1. Sebelum menulis kode, sebut ID fitur PRD yang sedang dikerjakan (F1–F7) dan acceptance criteria-nya. Kerjakan satu fitur per branch.
2. Ikuti struktur folder di bagian “Struktur folder dan migrasi”. File baru yang tidak cocok ke folder mana pun harus ditanyakan dulu.
3. Dilarang hardcode hasil AI atau ML. Data contoh hanya boleh ada di `#Preview`, dan tidak boleh ada flag `mockMode` di kode produksi.
4. Setiap pemanggilan Foundation Models lewat protokol `LookAdvisor` atau `SkinRoutineAdvisor` dan wajib punya versi aturan cadangan.
5. Inference ML dan render gambar berjalan di luar main actor. View hanya membaca state dari model `@Observable`.
6. Warna, font, dan radius hanya dari `Core/DesignSystem`. Ukuran dan copy diambil dari [canvas desain](https://claude.ai/artifact/6Pio5hUGYFK6i95kanPctt).
7. Semua teks UI masuk `Localizable.xcstrings`, dalam bahasa Indonesia santai sesuai canvas.
8. Foto dan data wajah tidak boleh dikirim ke jaringan. Tambahkan dependency baru hanya setelah ditanyakan.

### Definisi selesai

Sebuah fitur dianggap selesai kalau:

- [ ] Semua acceptance criteria-nya di PRD tercentang di iPhone asli
- [ ] Unit test untuk logika non-UI lulus: decoding YOLO, `LetterboxTransform`, skor keberanian aturan cadangan, dan `StoryCardRenderer` menghasilkan 1080×1920
- [ ] Jalan di satu device tanpa Apple Intelligence, memakai aturan cadangan
- [ ] VoiceOver bisa membaca semua tombol di layarnya
- [ ] Tidak ada warning concurrency Swift 6 baru
