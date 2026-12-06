"""Pengujian end-to-end SmartPOS memakai Flask test client dan database sementara.

Jalankan:  .venv\\Scripts\\python.exe tests\\smoke_test.py
"""
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

TEMP_DIR = tempfile.TemporaryDirectory()
DB_PATH = Path(TEMP_DIR.name) / "smartpos_test.db"
os.environ["SMARTPOS_DB_PATH"] = str(DB_PATH)
os.environ["SMARTPOS_EXPORT_DIR"] = str(Path(TEMP_DIR.name) / "exports")
os.environ["SMARTPOS_BACKUP_DIR"] = str(Path(TEMP_DIR.name) / "backups")

import init_db  # noqa: E402
import app as app_module  # noqa: E402
from openpyxl import load_workbook  # noqa: E402

RESULTS = []


def check(name, condition, detail=""):
    RESULTS.append((name, bool(condition)))
    status = "PASS" if condition else "FAIL"
    print(f"[{status}] {name}" + (f" — {detail}" if detail and not condition else ""))


def query(sql, params=()):
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    rows = connection.execute(sql, params).fetchall()
    connection.close()
    return rows


def query_one(sql, params=()):
    rows = query(sql, params)
    return rows[0] if rows else None


def transaction_count():
    return query_one("SELECT COUNT(*) AS n FROM transaksi")["n"]


def stock_of(product_id):
    return query_one("SELECT stok FROM produk WHERE id = ?", (product_id,))["stok"]


init_db.initialize_database()
counts_first = (
    query_one("SELECT COUNT(*) AS n FROM kategori")["n"],
    query_one("SELECT COUNT(*) AS n FROM produk")["n"],
)
init_db.initialize_database()
counts_second = (
    query_one("SELECT COUNT(*) AS n FROM kategori")["n"],
    query_one("SELECT COUNT(*) AS n FROM produk")["n"],
)
check("Database dibuat dari awal dan seed berulang tanpa duplikasi", counts_first == counts_second == (5, 15), counts_second)

client = app_module.app.test_client()


def get_text(path):
    response = client.get(path)
    return response, response.get_data(as_text=True)


print("\n== 1. Semua halaman utama dapat diakses ==")
for path in ["/", "/produk", "/kategori", "/kasir", "/transaksi", "/laporan", "/backup"]:
    response, _ = get_text(path)
    check(f"GET {path} mengembalikan 200", response.status_code == 200, response.status_code)

print("\n== 2. CRUD kategori ==")
response = client.post("/kategori/tambah", data={"nama_kategori": "Uji Kategori"}, follow_redirects=True)
check("Tambah kategori berhasil", "Kategori berhasil ditambahkan" in response.get_data(as_text=True))
response = client.post("/kategori/tambah", data={"nama_kategori": "Uji Kategori"}, follow_redirects=True)
check("Nama kategori duplikat ditolak", "sudah digunakan" in response.get_data(as_text=True))
test_category = query_one("SELECT * FROM kategori WHERE nama_kategori = 'Uji Kategori'")
response = client.post(f"/kategori/edit/{test_category['id']}", data={"nama_kategori": "Uji Kategori Edit"}, follow_redirects=True)
check("Edit kategori berhasil", "berhasil diubah" in response.get_data(as_text=True))
test_category = query_one("SELECT * FROM kategori WHERE nama_kategori = 'Uji Kategori Edit'")
minuman = query_one("SELECT * FROM kategori WHERE nama_kategori = 'Minuman'")
response = client.post(f"/kategori/hapus/{minuman['id']}", follow_redirects=True)
check("Kategori yang masih dipakai tidak dapat dihapus", "tidak dapat dihapus" in response.get_data(as_text=True))

print("\n== 3. CRUD produk, kode duplikat, pencarian, dan filter ==")
product_payload = {"kode_produk": "TST001", "nama_produk": "Produk Uji", "kategori_id": test_category["id"], "harga": "10000", "stok": "10"}
response = client.post("/produk/tambah", data=product_payload, follow_redirects=True)
check("Tambah produk berhasil", "Produk berhasil ditambahkan" in response.get_data(as_text=True))
test_product = query_one("SELECT * FROM produk WHERE kode_produk = 'TST001'")
response = client.post("/produk/tambah", data=product_payload, follow_redirects=True)
check("Kode produk duplikat ditolak", "Kode duplikat" in response.get_data(as_text=True))
response = client.post(f"/produk/edit/{test_product['id']}", data={"nama_produk": "Produk Uji Edit", "kategori_id": test_category["id"], "harga": "11500", "stok": "10"}, follow_redirects=True)
check("Edit produk berhasil", "Produk berhasil diubah" in response.get_data(as_text=True))
test_product = query_one("SELECT * FROM produk WHERE kode_produk = 'TST001'")
check("Perubahan produk tersimpan", test_product["nama_produk"] == "Produk Uji Edit" and test_product["harga"] == 11500)

response, text = get_text("/produk?q=TST001")
check("Pencarian kode/nama produk bekerja", "Produk Uji Edit" in text)
response, text = get_text("/produk?harga_min=11000&harga_max=12000")
check("Filter rentang harga bekerja", "Produk Uji Edit" in text and "Kopi Susu" not in text)
response, text = get_text(f"/produk?kategori={test_category['id']}")
check("Filter kategori bekerja", "Produk Uji Edit" in text and "Pulpen" not in text)
response, text = get_text("/produk?harga_min=20000&harga_max=10000")
check("Rentang harga terbalik memberi peringatan", "tidak valid" in text)

print("\n== 4. Transaksi multi-produk dengan diskon ==")
kopi = query_one("SELECT * FROM produk WHERE nama_produk = 'Kopi Susu'")
americano = query_one("SELECT * FROM produk WHERE nama_produk = 'Americano'")
stock_before = (stock_of(kopi["id"]), stock_of(americano["id"]))
response = client.post(
    "/kasir/checkout",
    data={"items": f"{kopi['id']}:2,{americano['id']}:1", "diskon": "2000", "jumlah_bayar": "50000"},
    follow_redirects=True,
)
text = response.get_data(as_text=True)
check("Checkout multi-produk berhasil", "Transaksi berhasil disimpan" in text)
check("Konfirmasi diskon tampil", "Diskon" in text)
last_transaction = query_one("SELECT * FROM transaksi ORDER BY id DESC LIMIT 1")
check("Diskon dan total tersimpan benar", last_transaction["diskon"] == 2000 and last_transaction["total_harga"] == 40000, dict(last_transaction))
check("Kembalian dihitung benar", last_transaction["kembalian"] == 10000, last_transaction["kembalian"])
check("Stok berkurang sesuai jumlah pembelian", (stock_of(kopi["id"]), stock_of(americano["id"])) == (stock_before[0] - 2, stock_before[1] - 1))
details = query(f"SELECT * FROM detail_transaksi WHERE transaksi_id = ? ORDER BY id", (last_transaction["id"],))
check("Detail transaksi menyimpan dua produk", len(details) == 2, len(details))
response, text = get_text(f"/transaksi/{last_transaction['id']}")
check("Detail transaksi menampilkan diskon", "Diskon" in text and "Rp2.000" in text)

print("\n== 5. Snapshot nama dan harga produk ==")
old_price = details[0]["harga_satuan"]
client.post(f"/produk/edit/{kopi['id']}", data={"nama_produk": kopi["nama_produk"], "kategori_id": kopi["kategori_id"], "harga": "99999", "stok": stock_of(kopi["id"])}, follow_redirects=True)
detail_after_edit = query_one("SELECT harga_satuan FROM detail_transaksi WHERE id = ?", (details[0]["id"],))
check("Riwayat transaksi tetap memakai harga saat transaksi", detail_after_edit["harga_satuan"] == old_price, detail_after_edit["harga_satuan"])
client.post(f"/produk/edit/{kopi['id']}", data={"nama_produk": kopi["nama_produk"], "kategori_id": kopi["kategori_id"], "harga": str(kopi["harga"]), "stok": stock_of(kopi["id"])}, follow_redirects=True)

print("\n== 6. Validasi transaksi dan rollback ==")
keripik = query_one("SELECT * FROM produk WHERE nama_produk = 'Keripik Kentang'")
keripik_stock = stock_of(keripik["id"])
count_before = transaction_count()
response = client.post("/kasir/checkout", data={"items": f"{keripik['id']}:999", "diskon": "0", "jumlah_bayar": "9999999"}, follow_redirects=True)
check("Stok tidak mencukupi menyebabkan transaksi ditolak", "tidak mencukupi" in response.get_data(as_text=True))
check("Stok tidak berubah setelah transaksi ditolak", stock_of(keripik["id"]) == keripik_stock)
check("Tidak ada transaksi tersimpan saat stok kurang", transaction_count() == count_before)

response = client.post("/kasir/checkout", data={"items": f"{americano['id']}:1", "diskon": "0", "jumlah_bayar": "1000"}, follow_redirects=True)
check("Pembayaran kurang menyebabkan transaksi ditolak", "kurang dari total" in response.get_data(as_text=True))
check("Tidak ada transaksi tersimpan saat bayar kurang", transaction_count() == count_before)

response = client.post("/kasir/checkout", data={"items": f"{americano['id']}:1", "diskon": "999999", "jumlah_bayar": "9999999"}, follow_redirects=True)
check("Diskon melebihi subtotal ditolak backend", "Diskon tidak boleh melebihi" in response.get_data(as_text=True))
check("Tidak ada transaksi tersimpan saat diskon tidak valid", transaction_count() == count_before)

stock_before_rollback = stock_of(kopi["id"])
response = client.post("/kasir/checkout", data={"items": f"{kopi['id']}:1,{keripik['id']}:999", "diskon": "0", "jumlah_bayar": "9999999"}, follow_redirects=True)
check("Transaksi dengan satu item gagal ditolak", "tidak mencukupi" in response.get_data(as_text=True))
check("Rollback membatalkan pengurangan stok item yang valid", stock_of(kopi["id"]) == stock_before_rollback)
check("Rollback tidak menyimpan transaksi", transaction_count() == count_before)

print("\n== 7. Laporan ==")
response, text = get_text("/laporan")
check("Halaman laporan menampilkan produk terlaris", "Lima Produk Terlaris" in text and "Kopi Susu" in text)
check("Halaman laporan menampilkan pendapatan per tanggal", "Pendapatan per Tanggal" in text)

print("\n== 8. Export Excel ==")
response = client.get("/transaksi/export")
check("Export Excel mengembalikan file xlsx", response.status_code == 200 and "spreadsheetml" in response.headers.get("Content-Type", ""), response.headers.get("Content-Type"))
excel_path = Path(TEMP_DIR.name) / "hasil_export.xlsx"
excel_path.write_bytes(response.data)
workbook = load_workbook(excel_path)
check("File Excel dapat dibuka", True)
check("Excel memiliki sheet rekap per produk", "Rekap Per Produk" in workbook.sheetnames, workbook.sheetnames)
recap_rows = list(workbook["Rekap Per Produk"].iter_rows(min_row=2, values_only=True))
check("Sheet rekap berisi data penjualan", any(row[0] == "Kopi Susu" for row in recap_rows), recap_rows[:3])

print("\n== 9. Backup database ==")
response = client.post("/backup/create", follow_redirects=True)
check("Backup berhasil dibuat", "Backup berhasil dibuat" in response.get_data(as_text=True))
backup_files = sorted(Path(os.environ["SMARTPOS_BACKUP_DIR"]).glob("*.db"))
check("File backup tersedia", len(backup_files) == 1, len(backup_files))
backup_name = backup_files[0].name
response = client.get(f"/backup/download/{backup_name}")
check("Backup dapat diunduh", response.status_code == 200 and response.data.startswith(b"SQLite format 3"))
backup_copy = Path(TEMP_DIR.name) / "backup_copy.db"
backup_copy.write_bytes(response.data)
backup_connection = sqlite3.connect(backup_copy)
table_count = backup_connection.execute("SELECT COUNT(*) FROM sqlite_master WHERE type = 'table'").fetchone()[0]
backup_connection.close()
check("File backup dapat dibuka sebagai SQLite", table_count >= 4, table_count)
response, text = get_text("/backup")
check("Halaman backup menampilkan file", backup_name in text)

print("\n== 10. Proteksi hapus dan pembersihan ==")
response = client.post(f"/produk/hapus/{kopi['id']}", follow_redirects=True)
check("Produk dengan riwayat transaksi tidak dapat dihapus", "riwayat transaksi" in response.get_data(as_text=True))
response = client.post(f"/produk/hapus/{test_product['id']}", follow_redirects=True)
check("Produk tanpa riwayat dapat dihapus", "Produk berhasil dihapus" in response.get_data(as_text=True))
response = client.post(f"/kategori/hapus/{test_category['id']}", follow_redirects=True)
check("Kategori kosong dapat dihapus", "Kategori berhasil dihapus" in response.get_data(as_text=True))

print("\n== 11. Ketahanan input (regresi bug) ==")
response = client.post("/kasir/checkout", data={"items": f"{americano['id']}:1", "jumlah_bayar": "20000"}, follow_redirects=True)
check("Checkout tanpa field diskon tetap berhasil", "Transaksi berhasil disimpan" in response.get_data(as_text=True))
response = client.post("/kasir/checkout", data={"items": f"{americano['id']}:1", "diskon": "-1000", "jumlah_bayar": "20000"}, follow_redirects=True)
check("Diskon negatif ditolak", "Diskon harus" in response.get_data(as_text=True))
response = client.post("/kasir/checkout", data={"items": "1:1:::", "diskon": "0", "jumlah_bayar": "20000"}, follow_redirects=True)
check("Format keranjang rusak ditolak dengan pesan ramah", "Format keranjang tidak valid" in response.get_data(as_text=True))
response = client.post("/kasir/checkout", data={"items": "abc:1", "diskon": "0", "jumlah_bayar": "20000"}, follow_redirects=True)
text = response.get_data(as_text=True)
check("Tidak ada pesan error Python mentah", "invalid literal for int" not in text and "not enough values" not in text)
response = client.post("/kasir/checkout", data={"items": "1:1,", "diskon": "0", "jumlah_bayar": "20000"}, follow_redirects=True)
check("Koma di akhir keranjang tidak membuat error", "invalid literal" not in response.get_data(as_text=True))

response, text = get_text("/produk?harga_min=abc")
check("Filter harga bukan angka diberi peringatan", "Harga minimum harus berupa angka" in text)
response, text = get_text("/transaksi?mulai=bukan-tanggal")
check("Filter tanggal tidak valid diberi peringatan", "Format tanggal harus" in text)

print("\n== 12. Paginasi ==")
# Produk dibuat lewat route aplikasi, bukan INSERT mentah, supaya stok awal
# ikut tercatat pada stok_mutasi (sama seperti penggunaan sebenarnya).
for index in range(25):
    client.post(
        "/produk/tambah",
        data={"kode_produk": f"PAG{index:03d}", "nama_produk": f"Produk Paginasi {index}", "kategori_id": "1", "supplier": "Uji", "harga": "1000", "stok": "5"},
    )
response, text = get_text("/produk")
check("Halaman pertama menampilkan 10 produk", text.count('href="/produk/edit/') == 10, text.count('href="/produk/edit/'))
check("Navigasi halaman muncul", "Menampilkan 1–10" in text and "Berikutnya" in text)
response, text = get_text("/produk?page=2")
check("Halaman kedua menampilkan data berikutnya", "Menampilkan 11–20" in text)
response, text = get_text("/produk?page=2&harga_min=1000&harga_max=2000")
check("Paginasi mempertahankan filter aktif", "harga_min=1000" in text, "filter hilang dari tautan")
response, text = get_text("/produk?page=999")
check("Nomor halaman berlebih tidak error", response.status_code == 200)

print("\n== 13. Menu aktif di sidebar ==")
for path, label in [("/produk", "Produk"), ("/laporan", "Laporan"), ("/kasir", "Kasir")]:
    response, text = get_text(path)
    check(f"Menu {label} ditandai aktif pada {path}", 'nav-link active' in text and label in text.split('nav-link active')[1][:200])

print("\n== 14. Supplier / merek produk ==")
response = client.post("/produk/tambah", data={"kode_produk": "SUP001", "nama_produk": "Produk Supplier", "kategori_id": minuman["id"], "supplier": "PT Sumber Makmur", "harga": "9000", "stok": "7"}, follow_redirects=True)
check("Produk dengan supplier dapat ditambahkan", "Produk berhasil ditambahkan" in response.get_data(as_text=True))
sup_product = query_one("SELECT * FROM produk WHERE kode_produk = 'SUP001'")
check("Supplier tersimpan di database", sup_product["supplier"] == "PT Sumber Makmur", sup_product["supplier"])
response, text = get_text("/produk?q=SUP001")
check("Supplier tampil di tabel produk", "PT Sumber Makmur" in text)
response, text = get_text("/produk?supplier=Sumber")
check("Filter supplier bekerja", "Produk Supplier" in text and "Pulpen" not in text)
response = client.post(f"/produk/edit/{sup_product['id']}", data={"nama_produk": "Produk Supplier", "kategori_id": minuman["id"], "supplier": "CV Baru", "harga": "9000", "stok": "7"}, follow_redirects=True)
check("Supplier dapat diubah", query_one("SELECT supplier FROM produk WHERE id = ?", (sup_product["id"],))["supplier"] == "CV Baru")

print("\n== 15. Stok masuk / keluar ==")
mutations_before = query_one("SELECT COUNT(*) AS n FROM stok_mutasi WHERE produk_id = ?", (sup_product["id"],))["n"]
response = client.post("/stok/tambah", data={"produk_id": sup_product["id"], "tipe": "masuk", "jumlah": "10", "keterangan": "Restok supplier"}, follow_redirects=True)
check("Stok masuk berhasil dicatat", "berhasil dicatat" in response.get_data(as_text=True))
check("Stok bertambah setelah stok masuk", stock_of(sup_product["id"]) == 17, stock_of(sup_product["id"]))
check("Mutasi baru tercatat", query_one("SELECT COUNT(*) AS n FROM stok_mutasi WHERE produk_id = ?", (sup_product["id"],))["n"] == mutations_before + 1)
last_mutation = query_one("SELECT * FROM stok_mutasi WHERE produk_id = ? ORDER BY id DESC LIMIT 1", (sup_product["id"],))
check("Stok akhir pada mutasi sesuai", last_mutation["stok_akhir"] == 17 and last_mutation["tipe"] == "masuk", dict(last_mutation))

response = client.post("/stok/tambah", data={"produk_id": sup_product["id"], "tipe": "keluar", "jumlah": "5", "keterangan": "Barang rusak"}, follow_redirects=True)
check("Stok keluar berhasil dicatat", "berhasil dicatat" in response.get_data(as_text=True))
check("Stok berkurang setelah stok keluar", stock_of(sup_product["id"]) == 12, stock_of(sup_product["id"]))

response = client.post("/stok/tambah", data={"produk_id": sup_product["id"], "tipe": "keluar", "jumlah": "9999", "keterangan": "Uji"}, follow_redirects=True)
check("Stok keluar melebihi stok ditolak", "tidak mencukupi" in response.get_data(as_text=True))
check("Stok tidak berubah saat mutasi ditolak", stock_of(sup_product["id"]) == 12)
response = client.post("/stok/tambah", data={"produk_id": sup_product["id"], "tipe": "aneh", "jumlah": "1"}, follow_redirects=True)
check("Tipe mutasi tidak valid ditolak", "Tipe mutasi" in response.get_data(as_text=True))
response = client.post("/stok/tambah", data={"produk_id": sup_product["id"], "tipe": "masuk", "jumlah": "0"}, follow_redirects=True)
check("Jumlah mutasi nol ditolak", "Jumlah harus" in response.get_data(as_text=True))

response, text = get_text("/stok")
check("Halaman stok menampilkan mutasi", "Stok Masuk" in text and "Produk Supplier" in text)
response, text = get_text(f"/stok?produk={sup_product['id']}&tipe=masuk")
check("Filter produk dan tipe bekerja", "Restok supplier" in text and "Barang rusak" not in text)
response, text = get_text("/stok?mulai=bukan-tanggal")
check("Filter tanggal stok divalidasi", "Format tanggal harus" in text)

print("\n== 16. Mutasi otomatis dari penjualan dan edit produk ==")
stock_before_sale = stock_of(sup_product["id"])
client.post("/kasir/checkout", data={"items": f"{sup_product['id']}:2", "diskon": "0", "jumlah_bayar": "30000"}, follow_redirects=True)
sale_mutation = query_one("SELECT * FROM stok_mutasi WHERE produk_id = ? ORDER BY id DESC LIMIT 1", (sup_product["id"],))
check("Penjualan mencatat mutasi keluar", sale_mutation["tipe"] == "keluar" and sale_mutation["jumlah"] == 2, dict(sale_mutation))
check("Stok akhir mutasi penjualan benar", sale_mutation["stok_akhir"] == stock_before_sale - 2)
check("Mutasi penjualan terhubung ke transaksi", sale_mutation["transaksi_id"] is not None)
client.post(f"/produk/edit/{sup_product['id']}", data={"nama_produk": "Produk Supplier", "kategori_id": minuman["id"], "supplier": "CV Baru", "harga": "9000", "stok": "50"}, follow_redirects=True)
correction = query_one("SELECT * FROM stok_mutasi WHERE produk_id = ? ORDER BY id DESC LIMIT 1", (sup_product["id"],))
check("Edit stok mencatat mutasi koreksi", correction["stok_akhir"] == 50 and "Koreksi" in correction["keterangan"], dict(correction))

print("\n== 17. Pengaturan toko ==")
response, text = get_text("/pengaturan")
check("Halaman pengaturan dapat dibuka", "Pengaturan Toko" in text)
response = client.post("/pengaturan", data={"nama_toko": "Toko Berkah", "alamat": "Jl. Merdeka 10", "telepon": "08123", "catatan_struk": "Sampai jumpa"}, follow_redirects=True)
check("Pengaturan tersimpan", "berhasil disimpan" in response.get_data(as_text=True))
setting = query_one("SELECT * FROM pengaturan WHERE id = 1")
check("Data pengaturan masuk database", setting["nama_toko"] == "Toko Berkah" and setting["alamat"] == "Jl. Merdeka 10", dict(setting))
response = client.post("/pengaturan", data={"nama_toko": "", "alamat": "", "telepon": "", "catatan_struk": ""}, follow_redirects=True)
check("Nama toko kosong ditolak", "Nama toko wajib diisi" in response.get_data(as_text=True))
response, text = get_text(f"/transaksi/{last_transaction['id']}")
check("Struk memakai nama toko dari pengaturan", "Toko Berkah" in text and "Sampai jumpa" in text)

print("\n== 18. Cetak laporan ==")
response, text = get_text("/laporan/cetak")
check("Halaman cetak laporan dapat dibuka", response.status_code == 200 and "Laporan Penjualan" in text)
check("Cetak laporan memuat identitas toko", "Toko Berkah" in text)
check("Cetak laporan menampilkan total pendapatan", "Total pendapatan" in text)
response, text = get_text("/laporan/cetak?mulai=bukan-tanggal")
check("Filter tanggal cetak divalidasi", "Format tanggal harus" in text)
response, text = get_text("/laporan/cetak?mulai=2000-01-01&sampai=2000-01-02")
check("Periode tanpa transaksi punya empty state", "Tidak ada transaksi pada periode ini" in text)

print("\n== 19. Pengelompokan riwayat per hari ==")
response, text = get_text("/transaksi")
check("Riwayat dikelompokkan dengan label hari", "Hari Ini" in text or "Kemarin" in text, "label hari tidak ditemukan")
check("Grup memiliki ringkasan total harian", "transaksi ·" in text)

print("\n== 20. Tombol + / - keranjang ada di halaman kasir ==")
response, text = get_text("/kasir")
check("Kasir menyediakan kolom scan/pencarian", 'id="product-search"' in text)
check("Produk kasir membawa kode untuk barcode", 'data-code="' in text)

print("\n== 21. Konsistensi stok vs riwayat mutasi ==")
inconsistent = query(
    """SELECT p.id, p.stok AS stok_produk,
    COALESCE(SUM(CASE WHEN m.tipe = 'masuk' THEN m.jumlah ELSE -m.jumlah END), 0) AS stok_mutasi
    FROM produk p LEFT JOIN stok_mutasi m ON m.produk_id = p.id
    GROUP BY p.id HAVING stok_produk != stok_mutasi"""
)
check("Stok setiap produk sama dengan total mutasi", not inconsistent, f"{len(inconsistent)} produk tidak konsisten")

print("\n== 22. Regresi audit fitur baru ==")
response, text = get_text("/stok?produk=abc")
check("Filter stok dengan produk tidak valid diberi peringatan", "harus dipilih dari daftar" in text)
response, text = get_text("/stok?tipe=asal")
check("Filter stok dengan tipe tidak valid diberi peringatan", "harus masuk atau keluar" in text)
response, text = get_text("/laporan/cetak?mulai=2099-01-01&sampai=2000-01-01")
check("Rentang tanggal cetak terbalik diberi peringatan", "tidak valid" in text)

produk_sebelum = query_one("SELECT COUNT(*) AS n FROM produk")["n"]
response = client.post("/produk/tambah", data={"kode_produk": "XSS001", "nama_produk": '<b>Bold</b> "kutip"', "kategori_id": minuman["id"], "supplier": "A&B", "harga": "1000", "stok": "2"}, follow_redirects=True)
check("Produk dengan karakter HTML dapat disimpan", query_one("SELECT COUNT(*) AS n FROM produk")["n"] == produk_sebelum + 1)
response, text = get_text("/kasir")
check("Nama produk berbahaya ter-escape di kasir", "&lt;b&gt;" in text and "<b>Bold</b>" not in text)

failed = [name for name, passed in RESULTS if not passed]
print("\n" + "=" * 60)
print(f"HASIL: {len(RESULTS) - len(failed)}/{len(RESULTS)} pengujian lulus")
if failed:
    print("Gagal:")
    for name in failed:
        print(" - " + name)
print("=" * 60)
TEMP_DIR.cleanup()
sys.exit(1 if failed else 0)
