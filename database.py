"""Fungsi koneksi dan penyiapan skema SQLite untuk SmartPOS."""
import os
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATABASE_DIR = BASE_DIR / "database"
# Path database dapat diganti lewat environment variable (dipakai oleh skrip pengujian).
DATABASE_PATH = Path(os.environ.get("SMARTPOS_DB_PATH", str(DATABASE_DIR / "smartpos.db")))


def get_db_connection():
    """Membuka koneksi dengan Row agar kolom dapat diakses memakai nama."""
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    # MATERI 1: Koneksi database SQLite
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


DEFAULT_CATEGORIES = ["Makanan", "Minuman", "Alat Tulis", "Elektronik", "Kebutuhan Harian"]
DEFAULT_PRODUCTS = [
    ("PRD001", "Kopi Susu", "Minuman", "PT Sumber Kopi", 15000, 30),
    ("PRD002", "Americano", "Minuman", "PT Sumber Kopi", 12000, 25),
    ("PRD003", "Air Mineral", "Minuman", "CV Tirta Jaya", 5000, 50),
    ("PRD004", "Roti Cokelat", "Makanan", "Bakery Sejahtera", 8000, 20),
    ("PRD005", "Pulpen", "Alat Tulis", "PT Alat Tulis Nusantara", 3000, 100),
    ("PRD006", "Buku Tulis", "Alat Tulis", "PT Alat Tulis Nusantara", 7000, 60),
    ("PRD007", "Pensil 2B", "Alat Tulis", "PT Alat Tulis Nusantara", 2500, 80),
    ("PRD008", "Penghapus", "Alat Tulis", "PT Alat Tulis Nusantara", 2000, 70),
    ("PRD009", "Keyboard USB", "Elektronik", "Toko Gadget Murah", 85000, 12),
    ("PRD010", "Mouse Wireless", "Elektronik", "Toko Gadget Murah", 120000, 8),
    ("PRD011", "Flashdisk 32GB", "Elektronik", "Toko Gadget Murah", 75000, 15),
    ("PRD012", "Mi Instan", "Kebutuhan Harian", "PT Pangan Makmur", 3500, 45),
    ("PRD013", "Tisu Wajah", "Kebutuhan Harian", "PT Pangan Makmur", 11000, 18),
    ("PRD014", "Sabun Mandi", "Kebutuhan Harian", "PT Pangan Makmur", 6000, 35),
    ("PRD015", "Keripik Kentang", "Makanan", "Bakery Sejahtera", 10000, 5),
]


def seed_defaults(connection):
    """Mengisi kategori dan produk bawaan hanya bila tabel masih kosong.

    Tujuannya agar aplikasi tetap berisi data contoh saat dijalankan langsung
    dengan `python app.py` tanpa lebih dulu menjalankan init_db.py.
    """
    if connection.execute("SELECT COUNT(*) FROM kategori").fetchone()[0]:
        return False
    for category in DEFAULT_CATEGORIES:
        connection.execute("INSERT OR IGNORE INTO kategori (nama_kategori) VALUES (?)", (category,))
    for code, name, category, supplier, price, stock in DEFAULT_PRODUCTS:
        connection.execute(
            """INSERT OR IGNORE INTO produk
            (kode_produk, nama_produk, kategori_id, supplier, harga, stok)
            VALUES (?, ?, (SELECT id FROM kategori WHERE nama_kategori = ?), ?, ?, ?)""",
            (code, name, category, supplier, price, stock),
        )
    connection.commit()
    return True


def ensure_schema(connection):
    """Menyiapkan skema terkini pada database baru maupun lama (idempoten).

    Dipanggil saat aplikasi start sehingga pengguna tidak wajib menjalankan
    init_db.py lebih dulu ketika memakai database versi lama.
    """
    schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
    connection.executescript(schema)

    columns = {row[1] for row in connection.execute("PRAGMA table_info(transaksi)")}
    if columns and "diskon" not in columns:
        connection.execute("ALTER TABLE transaksi ADD COLUMN diskon INTEGER NOT NULL DEFAULT 0")

    product_columns = {row[1] for row in connection.execute("PRAGMA table_info(produk)")}
    if product_columns and "supplier" not in product_columns:
        connection.execute("ALTER TABLE produk ADD COLUMN supplier TEXT NOT NULL DEFAULT ''")

    connection.execute(
        "INSERT OR IGNORE INTO pengaturan (id, nama_toko, alamat, telepon, catatan_struk) VALUES (1, ?, ?, ?, ?)",
        ("SmartPOS", "Jl. Contoh No. 1", "0812-0000-0000", "Terima kasih telah berbelanja."),
    )
    seed_defaults(connection)

    # Stok awal dicatat sekali per produk agar laporan mutasi punya titik awal.
    rows = connection.execute(
        """SELECT p.id, p.stok FROM produk p
        WHERE p.stok > 0 AND NOT EXISTS (SELECT 1 FROM stok_mutasi m WHERE m.produk_id = p.id)"""
    ).fetchall()
    for product_id, stock in rows:
        connection.execute(
            """INSERT INTO stok_mutasi (produk_id, tipe, jumlah, stok_akhir, keterangan, tanggal)
            VALUES (?, 'masuk', ?, ?, 'Stok awal', datetime('now', 'localtime'))""",
            (product_id, stock, stock),
        )
    connection.commit()


def initialize_database():
    """Menyiapkan database beserta skema dan data awal bawaan."""
    connection = sqlite3.connect(DATABASE_PATH)
    connection.execute("PRAGMA foreign_keys = ON")
    ensure_schema(connection)
    connection.close()
