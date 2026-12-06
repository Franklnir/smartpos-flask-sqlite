import sqlite3
from pathlib import Path

from openpyxl import load_workbook

base = Path(__file__).resolve().parent.parent
connection = sqlite3.connect(base / "database" / "smartpos.db")
connection.row_factory = sqlite3.Row

print("Transaksi terakhir:", dict(connection.execute("SELECT * FROM transaksi ORDER BY id DESC LIMIT 1").fetchone()))
print("Detail terakhir:", [dict(row) for row in connection.execute("SELECT nama_produk, harga_satuan, jumlah, subtotal FROM detail_transaksi WHERE transaksi_id = (SELECT MAX(id) FROM transaksi)")])
print("Stok Kopi/Americano:", [dict(row) for row in connection.execute("SELECT nama_produk, stok FROM produk WHERE nama_produk IN ('Kopi Susu','Americano')")])
print("Jumlah transaksi:", connection.execute("SELECT COUNT(*) FROM transaksi").fetchone()[0])

excel = base / "tests" / "contoh_export.xlsx"
workbook = load_workbook(excel)
print("Sheet Excel:", workbook.sheetnames)
print("Rekap produk:", [row for row in workbook["Rekap Per Produk"].iter_rows(min_row=1, max_row=4, values_only=True)])

backups = sorted((base / "backups").glob("*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
print("Backup terbaru:", backups[0].name if backups else "TIDAK ADA", backups[0].stat().st_size if backups else 0, "bytes")
if backups:
    check = sqlite3.connect(backups[0])
    print("Tabel di backup:", [row[0] for row in check.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")])
    check.close()
connection.close()
