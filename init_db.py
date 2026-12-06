"""Membuat schema dan mengisi data awal tanpa mengganggu data yang sudah ada."""
import sqlite3

from database import DATABASE_PATH, ensure_schema

CATEGORIES = ["Makanan", "Minuman", "Alat Tulis", "Elektronik", "Kebutuhan Harian"]
PRODUCTS = [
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


def initialize_database():
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE_PATH)
    connection.execute("PRAGMA foreign_keys = ON")
    # MATERI 2 & 9: schema, migrasi kolom, pengaturan default, dan stok awal.
    ensure_schema(connection)
    # MATERI 3: INSERT data. INSERT OR IGNORE membuat seed aman dijalankan berulang.
    for category in CATEGORIES:
        connection.execute("INSERT OR IGNORE INTO kategori (nama_kategori) VALUES (?)", (category,))
    for code, name, category, supplier, price, stock in PRODUCTS:
        connection.execute(
            """INSERT OR IGNORE INTO produk
            (kode_produk, nama_produk, kategori_id, supplier, harga, stok)
            VALUES (?, ?, (SELECT id FROM kategori WHERE nama_kategori = ?), ?, ?, ?)""",
            (code, name, category, supplier, price, stock),
        )
    # Mengisi supplier produk bawaan yang masih kosong (database hasil migrasi).
    for code, name, category, supplier, price, stock in PRODUCTS:
        connection.execute("UPDATE produk SET supplier = ? WHERE kode_produk = ? AND supplier = ''", (supplier, code))
    # Produk baru hasil seed butuh baris stok awal.
    ensure_schema(connection)
    # commit() menyimpan seluruh perubahan secara permanen.
    connection.commit()
    connection.close()
    print(f"Database siap: {DATABASE_PATH}")


if __name__ == "__main__":
    initialize_database()
