# Tadaa — instruksi untuk AI coding assistant

Tadaa adalah app iPhone (iOS 26+, SwiftUI, Swift 6) untuk mencoba makeup di wajah sendiri, lalu memberi tahu look itu cocok buat acara apa. Semua proses berjalan di device.

## Baca dulu sebelum coding

- `docs/PRD.md` — fitur F1–F7 dan acceptance criteria-nya. Ini sumber kebenaran untuk *apa* yang dibuat.
- `docs/SDD.md` — arsitektur, struktur folder, tipe data, dan spesifikasi Foundation Models. Ini sumber kebenaran untuk *bagaimana* membuatnya.
- Desain (ukuran, warna, copy): https://claude.ai/artifact/6Pio5hUGYFK6i95kanPctt

Kalau kode yang diminta bertentangan dengan PRD atau SDD, berhenti dan tanyakan dulu.

## Aturan

1. Sebelum menulis kode, sebut ID fitur PRD yang sedang dikerjakan (F1–F7) dan acceptance criteria-nya. Kerjakan satu fitur per branch.
2. Ikuti struktur folder di SDD ("Struktur folder dan migrasi"). File baru yang tidak cocok ke folder mana pun harus ditanyakan dulu.
3. Dilarang hardcode hasil AI atau ML. Data contoh hanya boleh ada di `#Preview`, dan tidak boleh ada flag `mockMode` di kode produksi.
4. Setiap pemanggilan Foundation Models lewat protokol `LookAdvisor` atau `SkinRoutineAdvisor`, dan wajib punya versi aturan cadangan untuk device tanpa Apple Intelligence.
5. Inference ML dan render gambar berjalan di luar main actor. View hanya membaca state dari model `@Observable`.
6. Warna, font, dan radius hanya dari `Core/DesignSystem`. Tidak ada hex di dalam view.
7. Semua teks UI masuk `Localizable.xcstrings`, dalam bahasa Indonesia santai sesuai desain.
8. Foto dan data wajah tidak boleh dikirim ke jaringan. Tambahkan dependency baru hanya setelah ditanyakan.
9. Jangan commit `_local/`, model ViT (> 100 MB), atau `Config.xcconfig` (berisi Facebook App ID).
10. AI assistant tidak menjalankan `git commit`, `git push`, atau operasi git lain yang mengubah history. Alif yang commit dan push sendiri lewat GitHub Desktop. Cukup ubah file, lalu sebutkan ringkasan perubahan dan saran pesan commit.

## Definisi selesai

- Semua acceptance criteria fitur itu di PRD tercentang di iPhone asli.
- Unit test untuk logika non-UI lulus.
- Jalan di device tanpa Apple Intelligence (memakai aturan cadangan).
- VoiceOver bisa membaca semua tombol di layar itu.
- Tidak ada warning concurrency Swift 6 baru.

## Kondisi repo saat ini

- Tahap 1 (fondasi) di branch `tahap-1/fondasi`: project sudah bernama Tadaa (`ios/Tadaa.xcodeproj`), design system ada di `Core/DesignSystem`, dan navigasi tab sudah jalan.
- Tab Kulit masih memakai layar cek kulit SkinLens v1 di `Features/SkinCheck`. Logika ML-nya (`Core/SkinAnalysis`) sudah memakai model asli; tampilannya didesain ulang di tahap 5.
- Studio, Lemari, dan Aku masih placeholder (`TDComingSoonView`).
- `AppEnvironment` dibuat saat layanan pertama (CameraService) masuk di tahap 2.
