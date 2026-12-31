# Tadaa — instruksi untuk AI coding assistant

Tadaa adalah app iPhone (iOS 26+, SwiftUI) yang mengubah scan badan dan muka jadi avatar 3D yang mirip user, lalu dipakai untuk padu padan baju milik user sendiri sesuai acara. Targetnya terlihat asli, bukan karakter game.

## Baca dulu sebelum coding

- `docs/PRD.md` — fitur F1–F10 dan acceptance criteria-nya. Ini sumber kebenaran untuk *apa* yang dibuat.
- `docs/SDD.md` — arsitektur, struktur folder, tipe data, dan spesifikasi Foundation Models. Ini sumber kebenaran untuk *bagaimana* membuatnya.
- Desain lama (warna dan komponen masih berlaku, layar Studio tidak): https://claude.ai/artifact/6Pio5hUGYFK6i95kanPctt

Kalau kode yang diminta bertentangan dengan PRD atau SDD, berhenti dan tanyakan dulu.

## Aturan

1. Sebelum menulis kode, sebut ID fitur PRD yang sedang dikerjakan (F1–F10) dan acceptance criteria-nya. Kerjakan satu fitur per branch.
2. Ikuti struktur folder di SDD ("Struktur folder dan migrasi"). File baru yang tidak cocok ke folder mana pun harus ditanyakan dulu.
3. Dilarang hardcode hasil AI atau ML. Data contoh hanya boleh ada di `#Preview`, dan tidak boleh ada flag `mockMode` di kode produksi.
4. Setiap pemanggilan Foundation Models lewat protokol `LookAdvisor` atau `SkinRoutineAdvisor`, dan wajib punya versi aturan cadangan untuk device tanpa Apple Intelligence.
5. Inference ML dan render gambar berjalan di luar main actor. View hanya membaca state dari model `@Observable`.
6. Warna, font, dan radius hanya dari `Core/DesignSystem`. Tidak ada hex di dalam view.
7. Semua teks UI masuk `Localizable.xcstrings`, dalam bahasa Indonesia santai sesuai desain.
8. Foto dan data wajah atau badan tidak boleh dikirim ke jaringan. Ekspor muka dan badan untuk notebook hanya ada di build DEBUG. Tambahkan dependency baru hanya setelah ditanyakan.
9. Jangan commit `_local/`, model ViT (> 100 MB), atau `Config.xcconfig` (berisi Facebook App ID).
10. AI assistant tidak menjalankan `git commit`, `git push`, atau operasi git lain yang mengubah history. Alif yang commit dan push sendiri lewat GitHub Desktop. Cukup ubah file, lalu sebutkan ringkasan perubahan dan saran pesan commit.

## Definisi selesai

- Semua acceptance criteria fitur itu di PRD tercentang di iPhone asli.
- Unit test untuk logika non-UI lulus.
- Jalan di device tanpa Apple Intelligence (memakai aturan cadangan).
- VoiceOver bisa membaca semua tombol di layar itu.
- Tidak ada warning concurrency Swift 6 baru.

## Kondisi repo saat ini

- Arah produk berubah 29 Desember 2026: Studio AR makeup (F3) dihapus, fokus ke avatar dan lemari.
- `AvatarStore` dipakai bersama oleh tab Avatar (F2) dan Lemari (F8).
- Bentuk badan hanya berasal dari scan. Jangan tambah slider bentuk badan.
- Muka user belum terpasang di avatar; data mukanya sudah ditangkap selama scan.
- Lemari masih memakai baju bawaan. Barang dari foto (F9) belum dibuat.
- Tab Kulit masih memakai layar SkinLens v1 di `Features/SkinCheck`.
