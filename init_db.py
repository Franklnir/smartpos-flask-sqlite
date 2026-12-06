"""Membuat schema dan mengisi data awal tanpa mengganggu data yang sudah ada."""
import sqlite3

from database import DATABASE_PATH, DEFAULT_CATEGORIES, DEFAULT_PRODUCTS, ensure_schema


def initialize_database():
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE_PATH)
    connection.execute("PRAGMA foreign_keys = ON")
    # MATERI 2 & 9: schema, migrasi kolom, pengaturan default, data bawaan, stok awal.
    ensure_schema(connection)
    # MATERI 3: INSERT data. INSERT OR IGNORE membuat seed aman dijalankan berulang.
    for category in DEFAULT_CATEGORIES:
        connection.execute("INSERT OR IGNORE INTO kategori (nama_kategori) VALUES (?)", (category,))
    for code, name, category, supplier, price, stock in DEFAULT_PRODUCTS:
        connection.execute(
            """INSERT OR IGNORE INTO produk
            (kode_produk, nama_produk, kategori_id, supplier, harga, stok)
            VALUES (?, ?, (SELECT id FROM kategori WHERE nama_kategori = ?), ?, ?, ?)""",
            (code, name, category, supplier, price, stock),
        )
    # Mengisi supplier produk bawaan yang masih kosong (database hasil migrasi).
    for code, name, category, supplier, price, stock in DEFAULT_PRODUCTS:
        connection.execute("UPDATE produk SET supplier = ? WHERE kode_produk = ? AND supplier = ''", (supplier, code))
    # Produk baru hasil seed butuh baris stok awal.
    ensure_schema(connection)
    # commit() menyimpan seluruh perubahan secara permanen.
    connection.commit()
    connection.close()
    print(f"Database siap: {DATABASE_PATH}")


if __name__ == "__main__":
    initialize_database()
