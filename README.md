# SmartPOS

SmartPOS adalah aplikasi Point of Sale sederhana berbahasa Indonesia untuk praktikum Flask dan SQLite. Fokusnya adalah CRUD, parameterized query, JOIN, transaksi database, laporan penjualan, ekspor Excel, dan backup database.

Mata kuliah: **Automation System**
Anggota kelompok:

1. **Irsyad** — 312310512
2. **Sena Dwi Ilham Santoso** — 312310803
3. **Muhammad Dhean Shfawan** — 312310139

## Teknologi

Python, Flask, Jinja2, SQLite melalui modul `sqlite3`, Bootstrap 5, JavaScript Vanilla, dan OpenPyXL. Tidak memakai ORM, SQLAlchemy, Node.js, atau database server.

## Pengembangan yang ditambahkan

1. **Filter produk berdasarkan rentang harga** (`GET /produk?harga_min=...&harga_max=...`)
   - Query `WHERE p.harga >= ? AND p.harga <= ?` dengan parameterized query.
   - Validasi bila harga minimum lebih besar dari maksimum.

2. **Lima produk terlaris dan ringkasan pendapatan per tanggal** (`GET /laporan`)
   - Produk terlaris memakai `SUM()`, `GROUP BY`, `ORDER BY`, dan `LIMIT 5` dengan `INNER JOIN`.
   - Ringkasan harian memakai `GROUP BY date(tanggal_transaksi)` dan ditampilkan sebagai grafik batang Bootstrap.

3. **Diskon transaksi dengan validasi backend**
   - Kolom baru `transaksi.diskon` (INTEGER Rupiah).
   - Diskon divalidasi di backend: tidak boleh negatif dan tidak boleh melebihi subtotal.
   - Total = subtotal − diskon; pembayaran tetap divalidasi terhadap total setelah diskon.
   - Kasir menampilkan subtotal, diskon, dan total secara langsung.

4. **Sheet rekap penjualan per produk pada export Excel**
   - File Excel kini memiliki tiga sheet: `Ringkasan Transaksi`, `Detail Penjualan`, dan `Rekap Per Produk`.
   - Rekap memakai `SUM(d.jumlah)`, `SUM(d.subtotal)`, dan `GROUP BY d.nama_produk` sehingga hanya menghitung transaksi yang ikut filter tanggal/kode.

5. **Laporan stok masuk dan stok keluar** (`GET /stok`)
   - Tabel baru `stok_mutasi` menyimpan produk, tipe (`masuk`/`keluar`), jumlah, stok akhir, keterangan, tanggal, dan relasi ke transaksi.
   - Mutasi tercatat otomatis dari penjualan, stok awal produk, dan koreksi stok lewat edit produk.
   - Form catat mutasi menolak stok keluar yang melebihi stok tersedia, tipe tidak valid, dan jumlah nol.
   - Ringkasan total masuk/keluar mengikuti filter produk, tipe, dan rentang tanggal.

6. **Field supplier/merek pada produk**
   - Kolom `produk.supplier` ditambahkan; tampil di form, tabel produk, dan bisa dicari lewat filter supplier.

7. **Halaman cetak laporan dan profil toko**
   - `GET /laporan/cetak` menampilkan laporan per periode dengan identitas toko dan ringkasan pendapatan, siap dicetak atau disimpan sebagai PDF.
   - `GET /pengaturan` menyimpan nama toko, alamat, telepon, dan catatan struk pada tabel `pengaturan` (satu baris). Data ini muncul di struk dan halaman cetak.

8. **Riwayat transaksi dikelompokkan per hari**
   - Transaksi dikelompokkan dengan label "Hari Ini", "Kemarin", atau tanggal, lengkap dengan jumlah transaksi dan total pendapatan per kelompok.

9. **Peningkatan kasir**
   - Tombol +/− pada setiap baris keranjang untuk mengubah jumlah tanpa mengulang klik produk.
   - Kolom "Scan / cari lalu Enter" untuk menambahkan produk berdasarkan kode atau nama.
   - Setiap kartu produk menampilkan kode produk agar mudah dicocokkan dengan barcode.

Fitur utama bawaan (dashboard, CRUD kategori/produk, kasir, riwayat transaksi, export Excel, backup database) tetap dipertahankan.

## Perubahan database

Kolom baru pada tabel `transaksi`:

```sql
diskon INTEGER NOT NULL DEFAULT 0 CHECK (diskon >= 0)
```

Kolom baru pada tabel `produk`:

```sql
supplier TEXT NOT NULL DEFAULT ''
```

Dua tabel baru:

```sql
CREATE TABLE stok_mutasi (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    produk_id INTEGER NOT NULL,
    tipe TEXT NOT NULL CHECK (tipe IN ('masuk', 'keluar')),
    jumlah INTEGER NOT NULL CHECK (jumlah > 0),
    stok_akhir INTEGER NOT NULL CHECK (stok_akhir >= 0),
    keterangan TEXT NOT NULL DEFAULT '',
    tanggal TEXT NOT NULL,
    transaksi_id INTEGER,
    FOREIGN KEY (produk_id) REFERENCES produk(id) ON DELETE RESTRICT,
    FOREIGN KEY (transaksi_id) REFERENCES transaksi(id) ON DELETE SET NULL
);

CREATE TABLE pengaturan (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    nama_toko TEXT NOT NULL DEFAULT 'SmartPOS',
    alamat TEXT NOT NULL DEFAULT '',
    telepon TEXT NOT NULL DEFAULT '',
    catatan_struk TEXT NOT NULL DEFAULT 'Terima kasih telah berbelanja.'
);
```

`init_db.py` menjalankan migrasi otomatis untuk database lama: kolom `diskon` dan `supplier` ditambahkan dengan `ALTER TABLE` bila belum ada, pengaturan default diisi, dan stok awal setiap produk dicatat sekali ke `stok_mutasi` (keterangan "Stok awal") agar laporan stok tidak kehilangan konteks.

## Perbaikan ketahanan (hasil audit)

1. **Diskon opsional** — field `diskon` yang tidak terkirim dianggap 0, sehingga checkout tidak lagi gagal bila JavaScript tidak berjalan.
2. **Validasi keranjang** — payload `items` yang rusak (`1:1:::`, `abc:1`, `1:`) ditolak dengan pesan "Format keranjang tidak valid", bukan error Python mentah.
3. **Pesan error aman** — detail teknis hanya masuk log server; pengguna melihat pesan yang mudah dipahami.
4. **Validasi filter** — harga dan tanggal yang bukan angka/tanggal valid diberi peringatan, tidak diabaikan diam-diam.
5. **Paginasi** — daftar produk dan riwayat transaksi dibatasi 10 baris per halaman memakai `LIMIT ? OFFSET ?`; filter tetap terbawa saat berpindah halaman.
6. **Menu aktif** — sidebar menandai halaman yang sedang dibuka.
7. **Riwayat mutasi tetap konsisten** — koreksi stok lewat edit produk dan penjualan sama-sama dicatat, sehingga `stok_mutasi` bisa dipakai untuk menelusuri selisih stok.
8. **Hapus produk aman** — mutasi stok sebuah produk ikut dibersihkan, tetapi produk yang sudah dipakai pada transaksi tetap tidak bisa dihapus.
9. **Migrasi otomatis saat start** — `python app.py` langsung menyiapkan skema terkini (kolom `diskon`/`supplier`, tabel `stok_mutasi` dan `pengaturan`, stok awal). Menjalankan aplikasi di atas database lama tanpa `init_db.py` tidak lagi menghasilkan error 500.
10. **Filter stok dan rentang tanggal cetak divalidasi** — produk/tipe yang tidak valid dan tanggal awal yang melewati tanggal akhir diberi peringatan.
11. **Regresi invariant stok** — pengujian otomatis membandingkan `stok` setiap produk dengan `SUM(masuk) − SUM(keluar)` pada `stok_mutasi`; selisih sekecil apa pun akan menggagalkan pengujian.

## Struktur project

```text
app.py            route, validasi, query SQL, export Excel, backup
database.py       koneksi SQLite (dapat diarahkan lewat environment variable)
schema.sql        struktur tabel dan index
init_db.py        pembuatan schema, migrasi, dan seed idempoten
templates/        tampilan Jinja2
static/           CSS dan JavaScript kasir
tests/            pengujian otomatis end-to-end
exports/          hasil export Excel
backups/          salinan database
database/         file smartpos.db
```

## Instalasi dan menjalankan

Windows:

```bash
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python init_db.py
python app.py
```

macOS/Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python init_db.py
python app.py
```

Buka `http://127.0.0.1:5000`. Secret key development dapat diganti lewat environment variable `SMARTPOS_SECRET_KEY`.

Catatan: `python init_db.py` **disarankan** dijalankan sekali untuk menyiapkan database dan data contoh. Namun bila terlewat, `python app.py` tetap berjalan: skema dibuat otomatis dan data contoh (5 kategori, 15 produk) diisi saat database masih kosong.

## Cara menguji

Pengujian otomatis (database sementara, tidak mengubah data asli):

```bash
.venv\Scripts\python.exe tests\smoke_test.py
```

Skrip menguji 109 skenario: seluruh halaman, CRUD kategori/produk, kode duplikat, pencarian, filter kategori, supplier, dan rentang harga, transaksi multi-produk, diskon, stok berkurang, stok kurang, pembayaran kurang, rollback, snapshot harga, laporan, export Excel tiga sheet, backup, proteksi hapus, ketahanan input rusak, paginasi, menu aktif, supplier, stok masuk/keluar, mutasi otomatis, pengaturan toko, cetak laporan, pengelompokan riwayat, elemen kasir, invariant stok, dan regresi hasil audit.

Pengujian manual di browser:

1. Buka Produk, isi harga minimum/maksimum atau supplier, lalu klik Cari.
2. Buka Kasir, klik produk, atur jumlah dengan tombol +/−, isi diskon dan jumlah bayar, lalu simpan. Coba juga ketik `PRD003` di kolom Scan lalu Enter.
3. Buka Stok Masuk/Keluar, catat stok masuk, lalu pastikan stok produk bertambah dan riwayatnya muncul.
4. Buka Laporan untuk melihat lima produk terlaris dan pendapatan per tanggal.
5. Buka Riwayat Transaksi untuk melihat pengelompokan per hari, lalu klik Export Excel.
6. Buka Pengaturan Toko, ubah nama toko, lalu buka Cetak Laporan dan Cetak Struk.
7. Buka Backup Database, klik Buat Backup, lalu unduh file `.db`.

## Hasil pengujian

- Pengujian otomatis: **109/109 lulus**.
- Pengujian server HTTP langsung: semua halaman (`/`, `/produk`, `/kategori`, `/kasir`, `/stok`, `/laporan`, `/laporan/cetak`, `/pengaturan`, `/transaksi`, `/backup`) mengembalikan status 200.
- Checkout live dengan diskon Rp2.000 dari subtotal Rp42.000 tersimpan sebagai total Rp40.000 dan kembalian Rp10.000.
- Stok masuk +25 tercatat dengan stok akhir 48; penjualan otomatis mencatat mutasi keluar dan terhubung ke kode transaksi.
- Export Excel berhasil dibuka dan berisi sheet `Rekap Per Produk`.
- Backup berhasil dibuat, diunduh, dan dibuka sebagai database SQLite.
- Nama toko dari pengaturan tampil pada struk dan halaman cetak laporan.

Contoh artefak pengujian yang ikut di repositori: `tests/contoh_export.xlsx`. File database dan backup sengaja tidak dikomit (lihat `.gitignore`); buat sendiri lewat `python init_db.py` dan menu **Backup Database**.

Screenshot aplikasi tersedia di folder `screenshots/`:

1. `01_dashboard.png` — dashboard dan lima transaksi terakhir.
2. `02_produk.png` — daftar produk.
3. `03_produk_filter_harga.png` — filter rentang harga Rp5.000–Rp15.000.
4. `04_kasir.png` — halaman kasir.
5. `05_laporan.png` — lima produk terlaris dan grafik pendapatan harian.
6. `06_riwayat_transaksi.png` — riwayat transaksi beserta kolom diskon.
7. `07_detail_transaksi.png` — struk dengan subtotal, diskon, total, dan kembalian.
8. `08_backup.png` — daftar backup database.
9. `09_kasir_diskon.png` — keranjang dengan diskon Rp2.000 dan total Rp40.000.
10. `11_produk_paginasi.png` — paginasi produk dan menu aktif.
11. `12_checkout_tanpa_diskon.png` — checkout berhasil tanpa mengisi field diskon.
12. `13_stok.png` — laporan stok masuk/keluar beserta ringkasannya.
13. `14_produk_supplier.png` — tabel produk dengan kolom supplier.
14. `15_riwayat_grup.png` — riwayat transaksi dikelompokkan per hari.
15. `16_cetak_laporan.png` — halaman cetak laporan dengan identitas toko.
16. `17_pengaturan.png` — halaman pengaturan toko.
17. `18_kasir_baru.png` — kasir dengan kolom scan/pencarian.
18. `19_kasir_keranjang.png` — keranjang dengan tombol +/− dan diskon.

## Query SQL penting

```sql
-- Filter rentang harga (parameterized query)
SELECT p.*, k.nama_kategori FROM produk p
INNER JOIN kategori k ON k.id = p.kategori_id
WHERE p.harga >= ? AND p.harga <= ?
ORDER BY p.nama_produk;

-- Lima produk terlaris
SELECT d.nama_produk, SUM(d.jumlah) AS total_terjual, SUM(d.subtotal) AS total_pendapatan
FROM detail_transaksi d
INNER JOIN transaksi t ON t.id = d.transaksi_id
GROUP BY d.nama_produk
ORDER BY total_terjual DESC
LIMIT 5;

-- Pendapatan per tanggal
SELECT date(tanggal_transaksi) AS tanggal, COUNT(*) AS jumlah_transaksi, SUM(total_harga) AS pendapatan
FROM transaksi
GROUP BY date(tanggal_transaksi)
ORDER BY tanggal DESC;

-- Rekap per produk untuk export Excel
SELECT d.nama_produk, SUM(d.jumlah) AS total_jumlah, SUM(d.subtotal) AS total_penjualan
FROM detail_transaksi d
INNER JOIN transaksi t ON t.id = d.transaksi_id
WHERE t.id IN (...)
GROUP BY d.nama_produk
ORDER BY total_jumlah DESC;

-- Mutasi stok dengan JOIN ke produk
SELECT m.*, p.kode_produk, p.nama_produk
FROM stok_mutasi m
INNER JOIN produk p ON p.id = m.produk_id
ORDER BY m.tanggal DESC, m.id DESC
LIMIT ? OFFSET ?;

-- Ringkasan stok masuk dan keluar memakai CASE di dalam SUM
SELECT COALESCE(SUM(CASE WHEN tipe = 'masuk' THEN jumlah END), 0) AS total_masuk,
       COALESCE(SUM(CASE WHEN tipe = 'keluar' THEN jumlah END), 0) AS total_keluar
FROM stok_mutasi;

-- Laporan cetak: jumlah item per transaksi dengan LEFT JOIN dan COUNT
SELECT t.kode_transaksi, t.tanggal_transaksi, t.diskon, t.total_harga,
       COUNT(d.id) AS jumlah_item, COALESCE(SUM(d.jumlah), 0) AS total_barang
FROM transaksi t
LEFT JOIN detail_transaksi d ON d.transaksi_id = t.id
GROUP BY t.id
ORDER BY t.tanggal_transaksi DESC;
```

Checkout memakai `BEGIN IMMEDIATE`, pengecekan stok, validasi diskon, lalu `commit()` atau `rollback()` sehingga seluruh perubahan bersifat atomik.

## Jawaban pertanyaan refleksi

1. **Mengapa harga pada `detail_transaksi` perlu disimpan ulang?** Agar riwayat transaksi tidak berubah ketika harga produk diedit di kemudian hari. Harga dan nama pada detail adalah snapshot saat transaksi terjadi.
2. **Apa perbedaan `commit()` dan `rollback()`?** `commit()` menyimpan seluruh perubahan secara permanen, sedangkan `rollback()` membatalkan perubahan yang belum disimpan sehingga database kembali ke kondisi sebelumnya.
3. **Mengapa input pengguna harus memakai parameterized query?** Agar input tidak dianggap sebagai perintah SQL, sehingga mencegah SQL injection dan menghindari error karena karakter khusus.
4. **Mengapa stok harus diperiksa ulang di backend?** Karena validasi frontend mudah dilewati. Backend memeriksa stok terbaru di dalam transaksi agar dua pembelian bersamaan tidak membuat stok minus.
5. **Apa manfaat `INNER JOIN` pada aplikasi ini?** Menggabungkan produk dengan kategori dan detail dengan transaksi sehingga data yang ditampilkan lengkap dan hanya baris yang berelasi yang ikut.
6. **Apa risiko menyalin database aktif memakai copy file biasa?** Salinan bisa tidak konsisten karena ada perubahan yang belum selesai/tertulis. Karena itu aplikasi memakai `sqlite3.Connection.backup()` yang menghasilkan salinan konsisten.
7. **Fitur apa yang paling sulit dibuat dan mengapa?** Checkout atomik, karena harus memvalidasi stok, diskon, dan pembayaran sekaligus serta memastikan semua perubahan dibatalkan bila satu langkah gagal.
8. **Jika aplikasi dipakai banyak kasir, apa yang perlu diperbaiki?** Perlu login dan hak akses, database server (bukan file lokal), penanganan konkurensi yang lebih kuat, serta audit log transaksi.

## Pembagian tugas anggota kelompok

| No | Nama anggota | NIM | Bagian yang dikerjakan |
|----|--------------|-----|------------------------|
| 1 | Irsyad | 312310512 | Skema database (`schema.sql`, `init_db.py`), CRUD produk & kategori, filter rentang harga, pengaturan toko |
| 2 | Sena Dwi Ilham Santoso | 312310803 | Checkout dan validasi transaksi, diskon, riwayat transaksi, laporan penjualan & cetak laporan |
| 3 | Muhammad Dhean Shfawan | 312310139 | Stok masuk/keluar, export Excel, backup database, desain antarmuka, dokumentasi & pengujian |

Catatan: setiap anggota wajib memahami seluruh bagian karena dosen dapat menanyakan route, query SQL, validasi, dan alur transaksi saat presentasi.

## Batasan

Aplikasi ditujukan untuk pembelajaran lokal: belum ada login, restore backup otomatis, pembayaran online, printer fisik, atau penguatan multi-user production.
