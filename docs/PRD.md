# Tadaa — PRD

Dec 29, 2026 · @Alif Tito · versi 2, menggantikan PRD MVP makeup (17 Des, ada di riwayat git)

## Ringkasan & visi

**Scan badanmu sekali, jadi avatar 3D yang mirip kamu, lalu padu padan bajumu sendiri untuk acara apa pun.**

Arah berubah pada 29 Desember 2026: AR makeup (Studio) dihapus supaya app fokus ke avatar 3D dan styling baju. Targetnya terlihat asli, bukan karakter game. Versi yang belum sampai ke sana dianggap langkah antara.

Prinsip yang dipakai untuk memutuskan setiap fitur:

- **Tinggal scan.** User tidak mengatur bentuk badan. Avatar menerjemahkan apa adanya yang terlihat kamera.
- **Terlihat nyata.** Muka, badan, dan baju berasal dari foto user sendiri.
- **Bebas styling.** App memberi inspirasi, user yang memutuskan.
- **Privasi di iPhone.** Foto muka dan badan tidak pernah keluar dari device, kecuali user sendiri yang membagikannya.
- **Menerima diri.** Tidak ada skor atau kata yang menilai wajah dan tubuh.

## Navigasi

| Tab | Isi |
| --- | --- |
| Beranda | Inspirasi dan outfit terakhir (dirombak di tahap 6) |
| Avatar | Scan, lihat hasil, scan ulang, koreksi |
| Kulit | Cek kulit, dibiarkan dulu |
| Lemari | Koleksi barang dan styling di avatar |
| Aku | Pengaturan |

## Fitur & acceptance criteria

Sebuah kriteria baru dicentang setelah dicek di iPhone asli.

### F1 — Pembuka dan izin kamera

- [ ] Pembuka menjelaskan avatar dan styling, dengan satu tombol utama
- [ ] Alasan butuh kamera dan soal privasi terlihat sebelum izin diminta
- [ ] Kalau izin ditolak, muncul penjelasan dan tombol ke Pengaturan

### F2 — Avatar dari scan

Sebagai user, aku cukup scan, lalu melihat diriku dalam bentuk 3D.

- [ ] Scan bisa dilakukan sendirian dengan kamera depan
- [ ] Scan bertahap: muka (depan, lalu ke tiap sisi dua kali: menengok sedikit dan hampir menyamping, lalu dongak dan nunduk, lalu muka dari dekat, merem, dan belakang kepala), lalu badan (depan, samping, belakang, samping)
- [ ] Muka dekat, merem, dan belakang kepala dilewat otomatis kalau tidak berhasil, tanpa menggagalkan scan
- [ ] Tiap komponen kepala punya model sendiri: muka, mata, kelopak, rambut, telinga, leher
- [ ] Setiap langkah dipandu tiga cara sekaligus: garis titik-titik yang memeragakan gerakannya, teks, dan suara
- [ ] Ukuran dan postur avatar mengikuti hasil scan
- [ ] Bahu, dada, perut, pinggang, pinggul, dan bokong berbentuk seperti aslinya; lingkarnya meleset paling banyak 2 cm dari meteran
- [ ] Muka bisa di-scan ulang tanpa mengulang badan
- [ ] Foto diambil otomatis begitu posisinya pas, tanpa menekan tombol
- [ ] Warna kulit dan rambut diambil dari foto
- [ ] Gaya rambut dikenali otomatis
- [ ] Tidak ada slider bentuk badan
- [ ] "Kurang mirip?" hanya berisi hal yang bisa salah dibaca kamera: tinggi, rambut, warna rambut, warna kulit
- [ ] Koreksi tinggi cukup sekali dan dipakai lagi di scan berikutnya

### F3 — Studio AR makeup

Dihapus pada 29 Desember 2026. Nomornya tidak dipakai lagi.

### F4 — Tadaa!: reveal outfit

- [ ] Menekan Tadaa! menampilkan avatar dengan outfit yang sudah jadi
- [ ] Muncul saran acara yang cocok, dari Foundation Models atau aturan cadangan
- [ ] "Ubah dikit" kembali ke Lemari dengan outfit yang sama

### F5 — Simpan outfit

- [ ] Outfit tersimpan: daftar barang, gambar avatar, nama
- [ ] Label acara dan tanggal opsional
- [ ] Outfit terakhir muncul di Beranda

### F6 — Story "Gladi vs Hari H"

- [ ] Kartu 1080×1920: avatar dengan outfit berdampingan dengan foto asli di acaranya
- [ ] Kalau belum ada foto Hari H, kartu hanya berisi avatar
- [ ] Dibagikan ke Instagram Stories atau share sheet iOS

### F7 — Cek kulit

Dibiarkan seperti sekarang sampai posisinya di produk ini diputuskan.

### F8 — Lemari dan styling

- [ ] User memadukan atasan, bawahan, sepatu, topi, dan aksesori di avatarnya
- [ ] Barang yang dipakai mengikuti bentuk badan dan postur avatar
- [ ] Tap barang di Lemari langsung memakaikannya di avatar asli, dengan progres dan keterangan pas atau longgar per bagian
- [ ] Baju bawaan tersedia sebagai contoh sebelum user punya koleksi sendiri

### F9 — Scan barang ke Lemari

Sebagai user, aku memfoto atau men-scan baju, celana, sepatu, atau aksesoriku dan melihatnya dipakai avatarku, dengan ukuran aslinya.

- [ ] App mengenali sendiri jenis barangnya dari foto; user cukup membetulkan kalau salah, dan hanya ditanya kalau app kurang yakin
- [ ] Baju dan celana cukup difoto dari atas; latar dibuang otomatis dan hasil potongannya dicek user dulu
- [ ] Ukuran baju terbaca dari foto tanpa meteran, salah paling banyak 1,5 cm untuk lebar dada dan panjang
- [ ] Sepatu dan aksesori di-scan muter jadi model 3D; di iPhone tanpa LiDAR ada penjelasan yang jelas
- [ ] Warna, motif, dan detail di avatar berasal dari foto asli; kertas putih opsional membuang warna lampu
- [ ] Foto bagian belakang opsional; tanpa itu, coraknya diteruskan dari depan
- [ ] Baju kesempitan kelihatan sempit dan yang kebesaran kelihatan longgar, dengan keterangan bagian mana
- [ ] Barang tersimpan di iPhone saja dan bisa dihapus
- [ ] Dalam tes, pemilik barang mengenali barangnya sendiri di avatar tanpa diberi tahu

### F10 — Inspirasi

- [ ] App punya koleksi inspirasi bawaan per acara, dengan gambar yang lisensinya jelas
- [ ] User bisa mengirim gambar ke Tadaa dari menu Bagikan (Instagram, TikTok, Pinterest, Foto) atau dari screenshot
- [ ] App mengenali barang di gambar itu dan mencari yang paling mirip di lemari user
- [ ] User bebas mengganti setiap barang yang disarankan

Tadaa tidak menarik konten langsung dari Instagram, TikTok, atau Pinterest. Gambar hanya masuk kalau user membagikannya.

## Kebutuhan non-fungsional

| Area | Kebutuhan |
| --- | --- |
| Device | iOS 26 ke atas; scan avatar butuh kamera TrueDepth |
| Foundation Models | Selalu punya aturan cadangan untuk iPhone tanpa Apple Intelligence |
| Privasi | Foto muka dan badan hanya di device |
| Aksesibilitas | Dynamic Type, VoiceOver, kontras ≥ 4.5:1, Reduce Motion |
| Bahasa | Bahasa Indonesia santai |
| Wellness | Tidak ada kata yang menilai tubuh; disclaimer di cek kulit |

## Urutan kerja

1. PRD dan SDD baru, Studio dihapus, tab Avatar dan Lemari dipisah
2. Muka user di avatar
3. Atasan dan bawahan dari foto (F9)
4. Sepatu, topi, aksesori (F9)
5. Simpan outfit, Tadaa!, Story (F4–F6)
6. Inspirasi dan Beranda baru (F10)

Urutan boleh berubah. Setiap perubahan arah dicatat di dokumen ini.

## Risiko

| Risiko | Mitigasi |
| --- | --- |
| Avatar terlihat seperti karakter game | Muka dan baju memakai foto asli; dinilai per tahap sebelum lanjut |
| Tinggi badan salah dibaca | Koreksi sekali, lalu diingat; isi otomatis dari app Kesehatan dipertimbangkan |
| Baju hasil foto tidak mirip aslinya | Mulai dari kaos polos dan bermotif, tes dengan baju Alif sendiri |
| Pinggang di atas 115 cm kurang akurat | Perlu data tambahan |
| Data BodyM non-komersial | Model ukuran dilatih ulang dengan data lain sebelum app dikomersialkan |

## Pertanyaan terbuka

- [ ] Boleh tidak foto **barang** (tanpa orang) diproses di server kalau hasil di iPhone kurang nyata?
- [ ] Posisi cek kulit di produk ini
- [ ] Lisensi repo, karena model jerawat mewarisi AGPL-3.0 dari Ultralytics
