# Tadaa — PRD (MVP)

Dec 17, 2026 · @Alif Tito

## Ringkasan & visi

Tadaa adalah app iPhone tempat Gen Z Indonesia bebas mencoba makeup di wajah aslinya lewat AR. Setelah user menekan **Tadaa!**, app memberi tahu look itu paling cocok untuk acara apa. MVP satu minggu ini fokus ke makeup dan cek kulit.

Visi jangka panjangnya adalah kembaran digital yang realistis (wajah dan badan) untuk mencoba makeup, rambut, dan outfit dari baju milik sendiri sebelum momen penting.

Empat prinsip produk yang dipakai untuk memutuskan setiap fitur:

- **Bebas dulu, saran kemudian.** User bereksplorasi tanpa harus memilih acara. App yang membaca look-nya lalu menyarankan acara.
- **Terlihat nyata.** Makeup dipasang di wajah asli lewat kamera, bukan di avatar kartun.
- **Privasi di iPhone.** Foto wajah dan hasil analisis tidak pernah keluar dari device, kecuali user sendiri yang membagikannya.
- **Menerima diri.** Tidak ada skor kecantikan atau kata yang menilai bentuk wajah dan tubuh.

## Masalah & target user

Gen Z sering ragu apakah look-nya pas sebelum keluar rumah. Mencoba makeup sungguhan butuh waktu, produk, dan bolak-balik hapus-pasang. Aplikasi try-on yang ada kebanyakan terasa seperti filter kartun atau dibuat untuk berjualan.

Target MVP: Gen Z Indonesia usia 18–26 tahun, semua gender, pengguna iPhone dengan iOS 26 ke atas.

Persona di bawah ini masih asumsi tim, belum hasil riset. Usability test di hari ke-7 akan menguji ketiganya.

| Persona | Situasi | Yang dia butuhkan dari Tadaa |
| --- | --- | --- |
| Nadia, 21, mahasiswi | Suka nongkrong di cafe dan bikin konten | Iseng coba look baru, lalu share ke Story |
| Raka, 24, fresh graduate | Mau terlihat rapi untuk interview tanpa kelihatan dandan | Tahu look mana yang “aman” untuk acara formal |
| Sasa, 19, pemula makeup | Takut salah pilih warna dan belum punya banyak produk | Coba warna di wajahnya sebelum beli |

## Tujuan & metrik sukses

MVP dianggap berhasil kalau 4 dari 5 peserta usability test bisa membuat, menyimpan, dan membagikan look tanpa dibantu. Semua hasil di demo berasal dari model asli, tanpa hardcode.

| Metrik | Target MVP | Cara ukur |
| --- | --- | --- |
| Peserta yang menyelesaikan alur Studio → Tadaa! → Simpan tanpa bantuan | ≥ 4 dari 5 | Usability test hari ke-7 |
| Frame rate AR makeup | ≥ 30 fps di iPhone 12 | Xcode Instruments di device |
| Waktu dari tombol Tadaa! sampai saran acara muncul | ≤ 3 detik | Log waktu di build debug |
| Waktu analisis cek kulit | ≤ 2 detik setelah model termuat | Log waktu di build debug |
| Hasil di demo yang di-hardcode | 0 | Code review sebelum demo |

Setelah rilis, tiga metrik produk yang dipantau: persentase sesi Studio yang sampai ke Tadaa!, persentase look yang disimpan, dan persentase look yang dibagikan ke Story.

## Scope MVP

MVP mencakup tujuh fitur, semuanya untuk makeup dan kulit. Avatar 3D dan fashion menunggu sampai fondasi ini stabil.

**Masuk MVP**

1. F1 — Pembuka dan izin kamera
2. F2 — Scan wajah tiga sudut (depan, kiri, kanan)
3. F3 — Studio: AR makeup live di wajah sendiri
4. F4 — Tadaa!: reveal look dan saran acara dari Foundation Models
5. F5 — Simpan look di iPhone, opsional dengan tanggal acara
6. F6 — Story “Gladi vs Hari H”: foto simulasi berdampingan dengan selfie asli di acaranya
7. F7 — Cek kulit: deteksi jerawat, tipe kulit, dan rutinitas pagi/malam

**Tidak masuk MVP**

- Avatar 3D dari scan badan
- Lemari 3D: baju sendiri dicoba di avatar (dikerjakan setelah MVP, lihat F8)
- Coba gaya rambut
- Akun, login, dan sinkronisasi cloud
- Belanja produk atau link afiliasi
- Bahasa Inggris dan Android

Tab Lemari tetap tampil di navigasi dengan label “Segera” supaya arah produknya terlihat saat demo.

## Fitur & acceptance criteria

Setiap fitur dianggap selesai kalau semua kriterianya tercentang di device asli, bukan hanya di simulator. Desain acuannya ada di [canvas Tadaa](https://claude.ai/artifact/6Pio5hUGYFK6i95kanPctt).

### F1 — Pembuka dan izin kamera

Sebagai user baru, aku mau langsung paham Tadaa itu apa dan kenapa butuh kamera, supaya aku nyaman memberi izin.

- [ ] Layar pembuka hanya punya satu tombol utama: “Scan wajahku dulu”
- [ ] Pesan “Wajahmu cuma diproses di iPhone ini” terlihat sebelum izin kamera diminta
- [ ] Kalau izin ditolak, muncul penjelasan dan tombol ke Settings, bukan layar kosong

### F2 — Scan wajah

Sebagai user, aku mau app mengenali wajahku dari beberapa sudut, supaya makeup-nya menempel pas.

- [ ] Panduan menunjukkan tiga sudut (Depan, Kiri, Kanan) dengan status selesai/aktif/belum
- [ ] Garis progres di sekitar wajah terisi sesuai sudut yang sudah tertangkap
- [ ] Ada peringatan kalau wajah tidak terdeteksi, terlalu gelap, atau memakai kacamata
- [ ] Hasil scan (landmark dan undertone) tersimpan lokal dan bisa diulang dari profil

### F3 — Studio AR makeup

Sebagai user, aku mau bebas mencoba makeup di wajahku secara live, tanpa harus memilih acara dulu.

- [ ] Lima kategori: Bibir, Pipi, Mata, Base, Alis, masing-masing minimal 5 shade
- [ ] Makeup mengikuti wajah secara real-time saat kepala bergerak, minimal 30 fps
- [ ] Slider intensitas 0–100% dengan label “tipis aja”, “pas”, “tebel sekalian”
- [ ] Tombol Sebelum/Sesudah, Acak, dan Undo berfungsi
- [ ] Satu tip personal di atas panel, berdasarkan undertone dari scan

### F4 — Tadaa!

Sebagai user, setelah selesai bereksperimen aku mau tahu look ini cocok buat ke mana.

- [ ] Menekan Tadaa! mengambil foto wajah dengan makeup AR
- [ ] Dalam ≤ 3 detik muncul satu kalimat saran utama, contohnya “Wah, ini cocok banget buat nongkrong di cafe fancy bareng bestie.”
- [ ] Muncul dua acara lain: satu yang cocok dengan sedikit penyesuaian, satu yang kurang pas beserta alasannya
- [ ] Saran dibuat oleh Foundation Models di device; kalau tidak tersedia, pakai aturan cadangan (lihat SDD)
- [ ] Tombol “Ubah dikit” kembali ke Studio dengan look yang sama

### F5 — Simpan look

Sebagai user, aku mau menyimpan look favorit dan, kalau mau, mengaitkannya ke tanggal acara.

- [ ] Look tersimpan lengkap: foto simulasi, daftar shade dan intensitas, saran acara
- [ ] Tanggal acara opsional; kalau diisi, app menjadwalkan pengingat di hari itu
- [ ] Look tersimpan muncul di Beranda sebagai “look terakhirmu”

### F6 — Story “Gladi vs Hari H”

Sebagai user, aku mau membagikan look simulasiku berdampingan dengan selfie asli saat sudah di acaranya.

- [ ] Di hari acara (atau kapan pun dari look tersimpan), user bisa mengambil “selfie Hari H”
- [ ] Kamera selfie Hari H menampilkan bayangan tipis foto simulasi supaya posenya mirip
- [ ] App membuat kartu Story 1080×1920: foto “Gladi di Tadaa” dan foto “Hari H” berdampingan, plus kalimat saran acaranya
- [ ] Kalau belum ada selfie Hari H, kartu Story hanya berisi foto simulasi dengan label “Gladi dulu”
- [ ] Tombol berbagi membuka Instagram Stories kalau terpasang; kalau tidak, membuka share sheet iOS
- [ ] Foto tidak pernah diunggah ke server Tadaa

### F7 — Cek kulit

Sebagai user, aku mau tahu kondisi kulitku hari ini dan cara merawatnya supaya makeup menempel bagus.

- [ ] Jerawat ditandai di foto dengan lingkaran yang bisa diketuk
- [ ] Ringkasan dalam satu kalimat: jumlah jerawat, tingkat (Bersih/Ringan/Sedang/Berat), dan tipe kulit
- [ ] Rutinitas Pagi/Malam berisi tiga langkah dari Foundation Models, dengan aturan cadangan
- [ ] Disclaimer “bukan diagnosis medis” selalu terlihat

### F8 — Lemari 3D (setelah MVP)

Sebagai user, aku mau memfoto bajuku sendiri dan melihatnya dipakai avatar 3D sebelum berangkat ke acara.

- [ ] Ukuran avatar mengikuti ukuran badan user, dan bisa dikoreksi lewat slider, tanpa kata yang menilai tubuh
- [ ] Wajah avatar mirip user, dibuat dari scan wajah di iPhone
- [ ] Avatar selalu memakai baju dalam dasar
- [ ] Ada baju bawaan: atasan dan celana dengan beberapa jenis, potongan, panjang, dan ukuran S sampai XL
- [ ] Foto baju otomatis dipisahkan dari latarnya
- [ ] Jenis baju dan titik pentingnya dikenali model di iPhone, dan user bisa menggeser titik yang salah
- [ ] Baju tampil di avatar dan ikut berubah saat bentuk badan diganti
- [ ] Baju tersimpan di Lemari dan foto tidak pernah keluar dari iPhone

Batasan versi pertama: kaos, kemeja, dan celana saja; kain belum disimulasikan jatuh atau berkibar; bagian belakang butuh foto kedua, kalau tidak ada warnanya diambil dari depan; personalisasi ukuran dan wajah dikerjakan bertahap, jadi versi awal masih memakai wajah manekin.

## Kebutuhan non-fungsional

Tadaa harus jalan di semua iPhone yang mendukung iOS 26. Saran berbasis Foundation Models hanya tersedia di iPhone yang mendukung Apple Intelligence, jadi setiap fitur AI wajib punya aturan cadangan.

| Area | Kebutuhan |
| --- | --- |
| Device | iOS 26 ke atas, semua iPhone yang didukung. Makeup dirender di atas kamera memakai landmark wajah dari Vision, yang tidak butuh TrueDepth atau ARKit (detail di [SDD](https://claude.ai/artifact/UZjJm92zJLf8Eke7b5TGSg)). |
| Foundation Models | Hanya tersedia di iPhone 15 Pro/Pro Max, seluruh seri iPhone 16 (termasuk 16e), dan seluruh seri iPhone 17 serta iPhone Air ([Apple](https://support.apple.com/en-gb/guide/iphone/aside/iph275f4d617/26/ios/26)). Device lain memakai aturan cadangan dengan format output yang sama. |
| Privasi | Semua foto, landmark wajah, dan hasil analisis disimpan dan diproses di device. Tidak ada server dan tidak ada analytics pihak ketiga. Foto keluar dari device hanya lewat tombol bagikan. |
| Performa | AR ≥ 30 fps. Model ML dimuat di background saat pertama dipakai. Tadaa! ≤ 3 detik, cek kulit ≤ 2 detik. |
| Aksesibilitas | Dynamic Type, label VoiceOver di semua tombol ikon, kontras teks ≥ 4.5:1, animasi berhenti saat Reduce Motion aktif. |
| Bahasa | Bahasa Indonesia santai. Semua teks di String Catalog supaya bahasa Inggris bisa menyusul. |
| Wellness | Tidak ada skor kecantikan, tidak ada kata negatif tentang fitur wajah atau tubuh, dan disclaimer medis di cek kulit. |

## Timeline 1 minggu

Urutan kerja dibagi 7 tahap dengan satu gate keputusan setelah tahap ke-3. Tanggal di diagram hanya perkiraan; jadwal sebenarnya mengikuti Alif.

| Tahap | Tech · Alif | Desain dan PM · Claude |
| --- | --- | --- |
| 1 | Project Tadaa, navigasi, design token | Design system final + token SwiftUI |
| 2 | Vision landmark + render bibir | Layar Story Gladi vs Hari H |
| 3 | Semua kategori makeup, slider, undo | Layar produk, profil, empty state |
| **Gate** | **Makeup live ≥ 30 fps dan terlihat nyata? Kalau belum, Studio pindah ke mode foto.** | |
| 4 | Tadaa!: foto + Foundation Models | Copy saran acara + aturan cadangan |
| 5 | Simpan look (SwiftData) + cek kulit | Pindahkan desain final ke Figma |
| 6 | Kartu Story, selfie Hari H, pengingat | Skrip usability test 5 orang |
| 7 | Polish, usability test, video demo | Rangkum hasil test + update README |

Tech dan desain berjalan paralel. Desain selalu satu langkah di depan, supaya tiap fitur sudah punya layar acuan saat mulai di-coding.

## Risiko, asumsi, dan pertanyaan terbuka

Risiko terbesar ada di AR makeup yang realistis dalam tiga hari. Kalau gagal, ada jalur cadangan berbasis foto diam supaya demo tetap utuh.

| Risiko | Dampak | Mitigasi |
| --- | --- | --- |
| AR makeup terlihat palsu atau di bawah 30 fps | Inti produk gagal | Gate di akhir hari ke-3: kalau belum layak, Studio pindah ke mode foto (makeup dirender di foto diam, bukan video live) |
| Foundation Models tidak tersedia di device penguji | Saran acara kosong | Aturan cadangan berbasis warna, intensitas, dan undertone dengan output yang sama |
| Model jerawat salah deteksi (recall 0.49) | User tidak percaya cek kulit | Tampilkan sebagai perkiraan, bisa diketuk untuk dihapus, dan pakai bahasa “kira-kira” |
| Berbagi ke Instagram Stories butuh Meta App ID | Tombol Story tidak langsung ke Instagram | Daftar Meta App ID di hari ke-1; selama belum ada, pakai share sheet iOS |
| Data wajah sensitif | Kepercayaan user dan review App Store | Privacy manifest, tanpa server, penjelasan sebelum izin kamera |

Asumsi yang dipakai di dokumen ini:

- Urutan kerja tetap 7 tahap seperti di timeline, tapi tanggalnya mengikuti ritme Alif.
- Kamu satu-satunya engineer, dan aku mengerjakan desain serta dokumen secara paralel.
- Shade makeup di MVP adalah palet buatan sendiri, belum terhubung ke produk atau brand nyata.

Pertanyaan terbuka:

- [ ] Facebook App ID untuk berbagi ke Instagram Stories sudah didaftarkan atau belum
- [ ] Output notebook yang berisi foto wajah dari dataset ACNE04 dihapus atau tidak sebelum repo publik
- [ ] Lisensi repo, karena model jerawat mewarisi AGPL-3.0 dari Ultralytics
