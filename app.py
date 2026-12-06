import os
import re
import sqlite3
from datetime import datetime
from pathlib import Path
from flask import Flask, flash, redirect, render_template, request, send_from_directory, url_for
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Border, Side
from openpyxl.utils import get_column_letter
from database import get_db_connection, DATABASE_PATH, BASE_DIR, ensure_schema

app = Flask(__name__)
app.secret_key = os.environ.get("SMARTPOS_SECRET_KEY", "smartpos-development-key")
EXPORT_DIR = Path(os.environ.get("SMARTPOS_EXPORT_DIR", str(BASE_DIR / "exports")))
BACKUP_DIR = Path(os.environ.get("SMARTPOS_BACKUP_DIR", str(BASE_DIR / "backups")))
EXPORT_DIR.mkdir(parents=True, exist_ok=True)
BACKUP_DIR.mkdir(parents=True, exist_ok=True)

# Database lama (sebelum fitur stok/supplier/pengaturan) otomatis dimigrasikan
# saat aplikasi start, sehingga `python app.py` tetap bisa dipakai tanpa init_db.py.
_startup_db = get_db_connection()
try:
    ensure_schema(_startup_db)
except Exception:
    app.logger.exception("Gagal menyiapkan skema database saat start")
finally:
    _startup_db.close()


def rupiah(value):
    return f"Rp{int(value or 0):,}".replace(",", ".")


def tanggal(value):
    try:
        return datetime.fromtimestamp(float(value)).strftime("%d-%m-%Y %H:%M")
    except (TypeError, ValueError, OSError):
        return value


app.jinja_env.filters["rupiah"] = rupiah
app.jinja_env.filters["tanggal"] = tanggal


def read_int(form, field, label, minimum=0):
    try:
        value = int(form.get(field, ""))
        if value < minimum:
            raise ValueError
        return value
    except (TypeError, ValueError):
        raise ValueError(f"{label} harus berupa angka minimal {minimum}.")


def get_pengaturan(db=None):
    """Mengambil pengaturan toko; selalu mengembalikan satu baris."""
    own = db is None
    if own:
        db = get_db_connection()
    row = db.execute("SELECT * FROM pengaturan WHERE id = 1").fetchone()
    if own:
        db.close()
    if row:
        return row
    return {"nama_toko": "SmartPOS", "alamat": "", "telepon": "", "catatan_struk": "Terima kasih telah berbelanja."}


def catat_mutasi(db, product_id, tipe, jumlah, stok_akhir, keterangan, transaksi_id=None):
    """Mencatat perubahan stok pada tabel stok_mutasi (dipanggil di dalam transaksi)."""
    db.execute(
        """INSERT INTO stok_mutasi (produk_id, tipe, jumlah, stok_akhir, keterangan, tanggal, transaksi_id)
        VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (product_id, tipe, jumlah, stok_akhir, keterangan, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), transaksi_id),
    )


@app.route("/")
def dashboard():
    db = get_db_connection()
    # MATERI 4: SELECT data; MATERI 8: ORDER BY dan LIMIT
    stats = db.execute("SELECT COUNT(*) AS total_produk, COALESCE(SUM(stok), 0) AS total_stok FROM produk").fetchone()
    today = datetime.now().strftime("%Y-%m-%d")
    today_stats = db.execute("SELECT COUNT(*) AS jumlah, COALESCE(SUM(total_harga), 0) AS pendapatan FROM transaksi WHERE date(tanggal_transaksi) = ?", (today,)).fetchone()
    low_stock = db.execute("SELECT p.*, k.nama_kategori FROM produk p INNER JOIN kategori k ON k.id = p.kategori_id WHERE p.stok <= 5 ORDER BY p.stok, p.nama_produk").fetchall()
    latest = db.execute("SELECT * FROM transaksi ORDER BY tanggal_transaksi DESC, id DESC LIMIT 5").fetchall()
    db.close()
    return render_template("dashboard.html", stats=stats, today_stats=today_stats, low_stock=low_stock, latest=latest)


@app.route("/laporan")
def laporan():
    db = get_db_connection()
    # MATERI 8: SUM, GROUP BY, ORDER BY, dan LIMIT untuk lima produk terlaris.
    top_products = db.execute(
        """SELECT d.nama_produk, SUM(d.jumlah) AS total_terjual, SUM(d.subtotal) AS total_pendapatan
        FROM detail_transaksi d
        INNER JOIN transaksi t ON t.id = d.transaksi_id
        GROUP BY d.nama_produk
        ORDER BY total_terjual DESC, total_pendapatan DESC
        LIMIT 5"""
    ).fetchall()
    # Ringkasan pendapatan per tanggal dengan GROUP BY.
    daily = db.execute(
        """SELECT date(tanggal_transaksi) AS tanggal, COUNT(*) AS jumlah_transaksi,
        COALESCE(SUM(total_harga), 0) AS pendapatan, COALESCE(SUM(diskon), 0) AS total_diskon
        FROM transaksi
        GROUP BY date(tanggal_transaksi)
        ORDER BY tanggal DESC
        LIMIT 14"""
    ).fetchall()
    summary = db.execute(
        "SELECT COUNT(*) AS total_transaksi, COALESCE(SUM(total_harga), 0) AS total_pendapatan, COALESCE(SUM(diskon), 0) AS total_diskon FROM transaksi"
    ).fetchone()
    db.close()
    max_revenue = max([row["pendapatan"] for row in daily] or [0]) or 1
    return render_template("laporan.html", top_products=top_products, daily=daily, summary=summary, max_revenue=max_revenue)


@app.route("/kategori")
def kategori():
    db = get_db_connection()
    rows = db.execute("SELECT k.*, COUNT(p.id) AS jumlah_produk FROM kategori k LEFT JOIN produk p ON p.kategori_id = k.id GROUP BY k.id ORDER BY k.nama_kategori").fetchall()
    db.close()
    return render_template("kategori.html", categories=rows)


@app.post("/kategori/tambah")
def kategori_tambah():
    name = request.form.get("nama_kategori", "").strip()
    if not name:
        flash("Nama kategori wajib diisi.", "danger")
    else:
        db = get_db_connection()
        try:
            db.execute("INSERT INTO kategori (nama_kategori) VALUES (?)", (name,)); db.commit(); flash("Kategori berhasil ditambahkan.", "success")
        except sqlite3.IntegrityError: flash("Nama kategori sudah digunakan.", "danger")
        finally: db.close()
    return redirect(url_for("kategori"))


@app.post("/kategori/edit/<int:category_id>")
def kategori_edit(category_id):
    name = request.form.get("nama_kategori", "").strip()
    if not name:
        flash("Nama kategori wajib diisi.", "danger")
        return redirect(url_for("kategori"))
    db = get_db_connection()
    try:
        db.execute("UPDATE kategori SET nama_kategori = ? WHERE id = ?", (name, category_id)); db.commit(); flash("Kategori berhasil diubah.", "success")
    except sqlite3.IntegrityError: flash("Nama kategori sudah digunakan.", "danger")
    finally: db.close()
    return redirect(url_for("kategori"))


@app.post("/kategori/hapus/<int:category_id>")
def kategori_hapus(category_id):
    db = get_db_connection()
    used = db.execute("SELECT COUNT(*) AS jumlah FROM produk WHERE kategori_id = ?", (category_id,)).fetchone()["jumlah"]
    if used:
        flash("Kategori tidak dapat dihapus karena masih digunakan produk.", "danger")
    else:
        db.execute("DELETE FROM kategori WHERE id = ?", (category_id,)); db.commit(); flash("Kategori berhasil dihapus.", "success")
    db.close(); return redirect(url_for("kategori"))


PER_PAGE = 10


def current_page():
    value = request.args.get("page", "1")
    return int(value) if value.isdigit() and int(value) > 0 else 1


def build_pagination(total, page, per_page=PER_PAGE):
    total_pages = max(1, (total + per_page - 1) // per_page)
    page = min(page, total_pages)
    return {
        "page": page,
        "per_page": per_page,
        "total": total,
        "total_pages": total_pages,
        "offset": (page - 1) * per_page,
        "has_prev": page > 1,
        "has_next": page < total_pages,
    }


def filter_args(*keys):
    """Parameter filter aktif tanpa 'page', dipakai untuk membangun tautan paginasi."""
    return {key: request.args.get(key, "") for key in keys if request.args.get(key, "")}


def product_form(product=None):
    db = get_db_connection(); categories = db.execute("SELECT * FROM kategori ORDER BY nama_kategori").fetchall(); db.close()
    return render_template("produk_form.html", product=product, categories=categories)


@app.route("/produk")
def produk():
    keyword = request.args.get("q", "").strip(); category = request.args.get("kategori", ""); low = request.args.get("stok_rendah", ""); sort = request.args.get("sort", "nama")
    price_min = request.args.get("harga_min", "").strip(); price_max = request.args.get("harga_max", "").strip(); supplier = request.args.get("supplier", "").strip()
    allowed = {"nama": "p.nama_produk ASC", "harga_asc": "p.harga ASC", "harga_desc": "p.harga DESC", "stok": "p.stok ASC"}
    clauses, params = [], []
    if keyword: clauses.append("(p.kode_produk LIKE ? OR p.nama_produk LIKE ?)"); params += [f"%{keyword}%", f"%{keyword}%"]
    if category.isdigit(): clauses.append("p.kategori_id = ?"); params.append(int(category))
    if low: clauses.append("p.stok <= 5")
    if supplier: clauses.append("p.supplier LIKE ?"); params.append(f"%{supplier}%")
    # MATERI 5: WHERE dengan rentang harga memakai parameterized query.
    if price_min and not price_min.isdigit():
        flash("Harga minimum harus berupa angka.", "warning"); price_min = ""
    if price_max and not price_max.isdigit():
        flash("Harga maksimum harus berupa angka.", "warning"); price_max = ""
    if price_min: clauses.append("p.harga >= ?"); params.append(int(price_min))
    if price_max: clauses.append("p.harga <= ?"); params.append(int(price_max))
    if price_min and price_max and int(price_min) > int(price_max):
        flash("Rentang harga tidak valid: harga minimum lebih besar dari maksimum.", "warning")
    sql = "SELECT p.*, k.nama_kategori FROM produk p INNER JOIN kategori k ON p.kategori_id = k.id"
    count_sql = "SELECT COUNT(*) AS total FROM produk p INNER JOIN kategori k ON p.kategori_id = k.id"
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    order = allowed.get(sort, allowed["nama"])
    db = get_db_connection()
    total = db.execute(count_sql + where, params).fetchone()["total"]
    pagination = build_pagination(total, current_page())
    # MATERI 8: LIMIT dan OFFSET untuk membatasi jumlah baris per halaman.
    products = db.execute(sql + where + " ORDER BY " + order + " LIMIT ? OFFSET ?", params + [pagination["per_page"], pagination["offset"]]).fetchall()
    categories = db.execute("SELECT * FROM kategori ORDER BY nama_kategori").fetchall(); db.close()
    return render_template("produk.html", products=products, categories=categories, q=keyword, selected_category=category, low=low, sort=sort, harga_min=price_min, harga_max=price_max, supplier=supplier, pagination=pagination, filter_args=filter_args("q", "kategori", "sort", "stok_rendah", "harga_min", "harga_max", "supplier"))


@app.route("/produk/tambah", methods=["GET", "POST"])
def produk_tambah():
    if request.method == "GET": return product_form()
    db = None
    try:
        code, name = request.form.get("kode_produk", "").strip(), request.form.get("nama_produk", "").strip()
        supplier = request.form.get("supplier", "").strip()
        category = read_int(request.form, "kategori_id", "Kategori", 1); price = read_int(request.form, "harga", "Harga"); stock = read_int(request.form, "stok", "Stok")
        if not code or not name: raise ValueError("Kode dan nama produk wajib diisi.")
        db = get_db_connection()
        cursor = db.execute("INSERT INTO produk (kode_produk, nama_produk, kategori_id, supplier, harga, stok) VALUES (?, ?, ?, ?, ?, ?)", (code, name, category, supplier, price, stock))
        # Stok awal produk baru langsung tercatat sebagai stok masuk.
        if stock > 0:
            catat_mutasi(db, cursor.lastrowid, "masuk", stock, stock, "Stok awal produk baru")
        db.commit(); flash("Produk berhasil ditambahkan.", "success"); return redirect(url_for("produk"))
    except (ValueError, sqlite3.IntegrityError) as error:
        if db is not None: db.rollback()
        flash("Gagal menambah produk: " + ("Kode duplikat atau kategori tidak valid." if isinstance(error, sqlite3.IntegrityError) else str(error)), "danger"); return product_form()
    finally:
        if db is not None: db.close()


@app.route("/produk/edit/<int:product_id>", methods=["GET", "POST"])
def produk_edit(product_id):
    db = get_db_connection()
    try: product = db.execute("SELECT * FROM produk WHERE id = ?", (product_id,)).fetchone()
    finally: db.close()
    if not product: flash("Produk tidak ditemukan.", "danger"); return redirect(url_for("produk"))
    if request.method == "GET": return product_form(product)
    db = None
    try:
        name = request.form.get("nama_produk", "").strip(); supplier = request.form.get("supplier", "").strip()
        category = read_int(request.form, "kategori_id", "Kategori", 1); price = read_int(request.form, "harga", "Harga"); stock = read_int(request.form, "stok", "Stok")
        if not name: raise ValueError("Nama produk wajib diisi.")
        db = get_db_connection(); db.execute("BEGIN IMMEDIATE")
        db.execute("UPDATE produk SET nama_produk = ?, kategori_id = ?, supplier = ?, harga = ?, stok = ? WHERE id = ?", (name, category, supplier, price, stock, product_id))
        # Perubahan stok manual tetap dicatat agar riwayat mutasi tidak bolong.
        selisih = stock - product["stok"]
        if selisih:
            catat_mutasi(db, product_id, "masuk" if selisih > 0 else "keluar", abs(selisih), stock, "Koreksi stok lewat edit produk")
        db.commit(); flash("Produk berhasil diubah.", "success"); return redirect(url_for("produk"))
    except (ValueError, sqlite3.IntegrityError) as error:
        if db is not None: db.rollback()
        flash("Gagal mengubah produk: " + str(error), "danger"); return product_form(product)
    finally:
        if db is not None: db.close()


@app.post("/produk/hapus/<int:product_id>")
def produk_hapus(product_id):
    db = get_db_connection()
    try:
        db.execute("BEGIN IMMEDIATE")
        # Riwayat mutasi stok bukan bukti transaksi, jadi boleh ikut dibersihkan.
        # Detail transaksi tetap dilindungi agar riwayat penjualan tidak rusak.
        db.execute("DELETE FROM stok_mutasi WHERE produk_id = ?", (product_id,))
        db.execute("DELETE FROM produk WHERE id = ?", (product_id,)); db.commit(); flash("Produk berhasil dihapus.", "success")
    except sqlite3.IntegrityError:
        db.rollback(); flash("Produk tidak dapat dihapus karena memiliki riwayat transaksi.", "danger")
    finally: db.close()
    return redirect(url_for("produk"))


@app.route("/kasir")
def kasir():
    db = get_db_connection(); products = db.execute("SELECT * FROM produk WHERE stok > 0 ORDER BY nama_produk").fetchall(); db.close(); return render_template("kasir.html", products=products)


@app.post("/kasir/checkout")
def checkout():
    db = None
    try:
        items = request.form.get("items", "")
        payment = read_int(request.form, "jumlah_bayar", "Jumlah bayar", 0)
        # Diskon opsional: bila field tidak dikirim, dianggap 0.
        discount = read_int(request.form, "diskon", "Diskon", 0) if request.form.get("diskon", "").strip() else 0
        requested = {}
        for part in items.split(","):
            part = part.strip()
            if not part:
                continue
            fields = part.split(":")
            if len(fields) != 2 or not fields[0].strip().isdigit() or not fields[1].strip().isdigit():
                raise ValueError("Format keranjang tidak valid.")
            pid, qty = int(fields[0]), int(fields[1])
            requested[pid] = requested.get(pid, 0) + qty
        if not requested: raise ValueError("Keranjang masih kosong.")
        if any(qty <= 0 for qty in requested.values()): raise ValueError("Jumlah pembelian tidak valid.")
        db = get_db_connection(); db.execute("BEGIN IMMEDIATE")
        verified = []
        for pid, qty in requested.items():
            product = db.execute("SELECT * FROM produk WHERE id = ?", (pid,)).fetchone()
            if not product: raise ValueError("Produk tidak tersedia.")
            if product["stok"] < qty: raise ValueError(f"Stok {product['nama_produk']} tidak mencukupi.")
            verified.append((product, qty))
        subtotal = sum(product["harga"] * qty for product, qty in verified)
        # MATERI 5: validasi diskon di backend, bukan hanya mengandalkan input HTML.
        if discount > subtotal: raise ValueError("Diskon tidak boleh melebihi subtotal transaksi.")
        total = subtotal - discount
        if payment < total: raise ValueError("Uang pembayaran kurang dari total transaksi.")
        code = "TRX-" + datetime.now().strftime("%Y%m%d%H%M%S%f")
        cursor = db.execute("INSERT INTO transaksi (kode_transaksi, tanggal_transaksi, diskon, total_harga, jumlah_bayar, kembalian) VALUES (?, ?, ?, ?, ?, ?)", (code, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), discount, total, payment, payment - total))
        transaction_id = cursor.lastrowid
        for product, qty in verified:
            db.execute("INSERT INTO detail_transaksi (transaksi_id, produk_id, nama_produk, harga_satuan, jumlah, subtotal) VALUES (?, ?, ?, ?, ?, ?)", (transaction_id, product["id"], product["nama_produk"], product["harga"], qty, product["harga"] * qty))
            updated = db.execute("UPDATE produk SET stok = stok - ? WHERE id = ? AND stok >= ?", (qty, product["id"], qty))
            if updated.rowcount != 1: raise ValueError("Stok berubah dan tidak mencukupi.")
            catat_mutasi(db, product["id"], "keluar", qty, product["stok"] - qty, f"Penjualan {code}", transaction_id)
        # MATERI 11: COMMIT dan ROLLBACK — atomicity: semua berhasil atau semua dibatalkan.
        db.commit(); db.close(); db = None
        message = "Transaksi berhasil disimpan."
        if discount: message += f" Diskon {rupiah(discount)} diterapkan."
        flash(message, "success"); return redirect(url_for("transaksi_detail", transaction_id=transaction_id))
    except ValueError as error:
        if db is not None: db.rollback(); db.close()
        flash("Transaksi gagal: " + str(error), "danger"); return redirect(url_for("kasir"))
    except Exception as error:
        if db is not None: db.rollback(); db.close()
        # Detail teknis hanya masuk log, pengguna menerima pesan yang mudah dipahami.
        app.logger.exception("Checkout gagal (items=%r, jumlah_bayar=%r): %s", request.form.get("items"), request.form.get("jumlah_bayar"), error)
        flash("Transaksi gagal: terjadi kesalahan saat menyimpan. Silakan coba lagi.", "danger"); return redirect(url_for("kasir"))


def valid_date(value):
    if not value:
        return ""
    try:
        datetime.strptime(value, "%Y-%m-%d")
        return value
    except ValueError:
        flash("Format tanggal harus YYYY-MM-DD.", "warning")
        return ""


def transaction_filters():
    code = request.args.get("kode", "").strip(); start = valid_date(request.args.get("mulai", "").strip()); end = valid_date(request.args.get("sampai", "").strip())
    clauses, params = [], []
    if code: clauses.append("kode_transaksi LIKE ?"); params.append(f"%{code}%")
    if start: clauses.append("date(tanggal_transaksi) >= ?"); params.append(start)
    if end: clauses.append("date(tanggal_transaksi) <= ?"); params.append(end)
    return code, start, end, clauses, params


def group_by_day(rows):
    """Mengelompokkan transaksi per tanggal dengan label yang mudah dibaca."""
    today = datetime.now().date()
    groups = []
    for row in rows:
        day = row["tanggal_transaksi"][:10]
        if not groups or groups[-1]["day"] != day:
            groups.append({"day": day, "label": day_label(day, today), "records": [], "pendapatan": 0})
        groups[-1]["records"].append(row)
        groups[-1]["pendapatan"] += row["total_harga"]
    return groups


def day_label(day, today):
    try:
        value = datetime.strptime(day, "%Y-%m-%d").date()
    except ValueError:
        return day
    selisih = (today - value).days
    if selisih == 0:
        return f"Hari Ini — {value.strftime('%d-%m-%Y')}"
    if selisih == 1:
        return f"Kemarin — {value.strftime('%d-%m-%Y')}"
    return value.strftime("%d-%m-%Y")


@app.route("/transaksi")
def transaksi():
    code, start, end, clauses, params = transaction_filters()
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    db = get_db_connection()
    total = db.execute("SELECT COUNT(*) AS total FROM transaksi" + where, params).fetchone()["total"]
    pagination = build_pagination(total, current_page())
    rows = db.execute("SELECT * FROM transaksi" + where + " ORDER BY tanggal_transaksi DESC, id DESC LIMIT ? OFFSET ?", params + [pagination["per_page"], pagination["offset"]]).fetchall()
    db.close()
    return render_template("transaksi.html", transactions=rows, groups=group_by_day(rows), code=code, start=start, end=end, pagination=pagination, filter_args=filter_args("kode", "mulai", "sampai"))


@app.route("/transaksi/<int:transaction_id>")
def transaksi_detail(transaction_id):
    db = get_db_connection(); transaction = db.execute("SELECT * FROM transaksi WHERE id = ?", (transaction_id,)).fetchone(); details = db.execute("SELECT d.*, p.kode_produk FROM detail_transaksi d INNER JOIN produk p ON p.id = d.produk_id WHERE d.transaksi_id = ?", (transaction_id,)).fetchall(); setting = get_pengaturan(db); db.close()
    if not transaction: flash("Transaksi tidak ditemukan.", "danger"); return redirect(url_for("transaksi"))
    return render_template("transaksi_detail.html", transaction=transaction, details=details, setting=setting)


def make_excel(rows, details, recap):
    workbook = Workbook(); summary = workbook.active; summary.title = "Ringkasan Transaksi"; detail_sheet = workbook.create_sheet("Detail Penjualan"); recap_sheet = workbook.create_sheet("Rekap Per Produk")
    headers = ["Nomor", "Kode transaksi", "Tanggal", "Diskon", "Total harga", "Jumlah bayar", "Kembalian"]
    summary.append(headers)
    for number, row in enumerate(rows, 1): summary.append([number, row["kode_transaksi"], row["tanggal_transaksi"], row["diskon"], row["total_harga"], row["jumlah_bayar"], row["kembalian"]])
    detail_sheet.append(["Kode transaksi", "Tanggal", "Nama produk", "Harga satuan", "Jumlah", "Subtotal"])
    for row in details: detail_sheet.append(list(row))
    # MATERI 12: rekap penjualan per produk disusun dari hasil GROUP BY.
    recap_sheet.append(["Nama produk", "Total terjual", "Total pendapatan"])
    for row in recap: recap_sheet.append([row["nama_produk"], row["total_jumlah"], row["total_penjualan"]])
    header_fill = PatternFill("solid", fgColor="173B63"); thin = Side(style="thin", color="B7C4D3")
    for sheet in workbook.worksheets:
        sheet.freeze_panes = "A2"; sheet.auto_filter.ref = sheet.dimensions
        for cell in sheet[1]: cell.font = Font(bold=True, color="FFFFFF"); cell.fill = header_fill; cell.border = Border(bottom=thin)
        for column in sheet.columns: sheet.column_dimensions[get_column_letter(column[0].column)].width = min(max(max(len(str(c.value or "")) for c in column) + 2, 12), 28)
        for row in sheet.iter_rows(min_row=2):
            for cell in row: cell.border = Border(bottom=thin)
    for row in summary.iter_rows(min_row=2, min_col=4, max_col=7):
        for cell in row: cell.number_format = '"Rp"#,##0'
    for row in detail_sheet.iter_rows(min_row=2, min_col=4, max_col=4): row[0].number_format = '"Rp"#,##0'
    for row in detail_sheet.iter_rows(min_row=2, min_col=6, max_col=6): row[0].number_format = '"Rp"#,##0'
    for row in recap_sheet.iter_rows(min_row=2, min_col=3, max_col=3): row[0].number_format = '"Rp"#,##0'
    last_data_row = summary.max_row
    total_row = last_data_row + 2; summary.cell(total_row, 2, "Total pendapatan"); summary.cell(total_row, 5, f"=SUM(E2:E{last_data_row})" if last_data_row >= 2 else 0); summary.cell(total_row, 5).number_format = '"Rp"#,##0'
    recap_data_end = recap_sheet.max_row
    recap_total_row = recap_data_end + 2; recap_sheet.cell(recap_total_row, 1, "Total")
    recap_sheet.cell(recap_total_row, 2, f"=SUM(B2:B{recap_data_end})" if recap_data_end >= 2 else 0)
    recap_sheet.cell(recap_total_row, 3, f"=SUM(C2:C{recap_data_end})" if recap_data_end >= 2 else 0); recap_sheet.cell(recap_total_row, 3).number_format = '"Rp"#,##0'
    filename = "laporan_penjualan_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".xlsx"; path = EXPORT_DIR / filename; workbook.save(path); return filename


@app.route("/transaksi/export")
def export_excel():
    code, start, end, clauses, params = transaction_filters(); sql = "SELECT * FROM transaksi" + ((" WHERE " + " AND ".join(clauses)) if clauses else "") + " ORDER BY tanggal_transaksi DESC"; db = get_db_connection(); rows = db.execute(sql, params).fetchall(); ids = [row["id"] for row in rows]
    details, recap = [], []
    if ids:
        placeholders = ",".join("?" * len(ids)); details = db.execute(f"SELECT t.kode_transaksi, t.tanggal_transaksi, d.nama_produk, d.harga_satuan, d.jumlah, d.subtotal FROM detail_transaksi d INNER JOIN transaksi t ON t.id = d.transaksi_id WHERE t.id IN ({placeholders}) ORDER BY t.tanggal_transaksi DESC", ids).fetchall()
        # Rekap per produk hanya menghitung transaksi yang sesuai filter tanggal/kode.
        recap = db.execute(f"SELECT d.nama_produk, SUM(d.jumlah) AS total_jumlah, SUM(d.subtotal) AS total_penjualan FROM detail_transaksi d INNER JOIN transaksi t ON t.id = d.transaksi_id WHERE t.id IN ({placeholders}) GROUP BY d.nama_produk ORDER BY total_jumlah DESC, d.nama_produk ASC", ids).fetchall()
    db.close(); filename = make_excel(rows, details, recap); return send_from_directory(EXPORT_DIR, filename, as_attachment=True)


@app.route("/stok")
def stok():
    product_id = request.args.get("produk", "").strip()
    tipe = request.args.get("tipe", "").strip()
    if product_id and not product_id.isdigit():
        flash("Produk pada filter stok harus dipilih dari daftar.", "warning"); product_id = ""
    if tipe and tipe not in ("masuk", "keluar"):
        flash("Tipe mutasi pada filter harus masuk atau keluar.", "warning"); tipe = ""
    start = valid_date(request.args.get("mulai", "").strip()); end = valid_date(request.args.get("sampai", "").strip())
    clauses, params = [], []
    if product_id.isdigit(): clauses.append("m.produk_id = ?"); params.append(int(product_id))
    if tipe in ("masuk", "keluar"): clauses.append("m.tipe = ?"); params.append(tipe)
    if start: clauses.append("date(m.tanggal) >= ?"); params.append(start)
    if end: clauses.append("date(m.tanggal) <= ?"); params.append(end)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    db = get_db_connection()
    total = db.execute("SELECT COUNT(*) AS total FROM stok_mutasi m" + where, params).fetchone()["total"]
    pagination = build_pagination(total, current_page())
    # MATERI 9: INNER JOIN mutasi dengan produk agar kode dan nama ikut tampil.
    rows = db.execute(
        """SELECT m.*, p.kode_produk, p.nama_produk FROM stok_mutasi m
        INNER JOIN produk p ON p.id = m.produk_id""" + where + " ORDER BY m.tanggal DESC, m.id DESC LIMIT ? OFFSET ?",
        params + [pagination["per_page"], pagination["offset"]],
    ).fetchall()
    ringkasan = db.execute(
        """SELECT COALESCE(SUM(CASE WHEN tipe = 'masuk' THEN jumlah END), 0) AS total_masuk,
        COALESCE(SUM(CASE WHEN tipe = 'keluar' THEN jumlah END), 0) AS total_keluar
        FROM stok_mutasi m""" + where, params
    ).fetchone()
    products = db.execute("SELECT id, kode_produk, nama_produk FROM produk ORDER BY nama_produk").fetchall()
    db.close()
    return render_template("stok.html", mutations=rows, products=products, ringkasan=ringkasan, selected_product=product_id, selected_tipe=tipe, start=start, end=end, pagination=pagination, filter_args=filter_args("produk", "tipe", "mulai", "sampai"))


@app.post("/stok/tambah")
def stok_tambah():
    db = None
    try:
        product_id = read_int(request.form, "produk_id", "Produk", 1)
        tipe = request.form.get("tipe", "masuk").strip()
        if tipe not in ("masuk", "keluar"): raise ValueError("Tipe mutasi harus masuk atau keluar.")
        jumlah = read_int(request.form, "jumlah", "Jumlah", 1)
        keterangan = request.form.get("keterangan", "").strip() or ("Stok masuk" if tipe == "masuk" else "Stok keluar")
        db = get_db_connection(); db.execute("BEGIN IMMEDIATE")
        product = db.execute("SELECT * FROM produk WHERE id = ?", (product_id,)).fetchone()
        if not product: raise ValueError("Produk tidak ditemukan.")
        if tipe == "keluar" and product["stok"] < jumlah:
            raise ValueError(f"Stok {product['nama_produk']} tidak mencukupi (tersedia {product['stok']}).")
        stok_baru = product["stok"] + jumlah if tipe == "masuk" else product["stok"] - jumlah
        db.execute("UPDATE produk SET stok = ? WHERE id = ?", (stok_baru, product_id))
        catat_mutasi(db, product_id, tipe, jumlah, stok_baru, keterangan)
        db.commit(); db.close(); db = None
        flash(f"Stok {tipe} {jumlah} untuk {product['nama_produk']} berhasil dicatat. Stok akhir {stok_baru}.", "success")
    except ValueError as error:
        if db is not None: db.rollback(); db.close()
        flash("Gagal mencatat mutasi: " + str(error), "danger")
    except Exception as error:
        if db is not None: db.rollback(); db.close()
        app.logger.exception("Gagal mencatat mutasi stok: %s", error)
        flash("Gagal mencatat mutasi: terjadi kesalahan pada server.", "danger")
    return redirect(url_for("stok"))


@app.route("/pengaturan", methods=["GET", "POST"])
def pengaturan():
    db = get_db_connection()
    if request.method == "POST":
        try:
            nama_toko = request.form.get("nama_toko", "").strip()
            if not nama_toko: raise ValueError("Nama toko wajib diisi.")
            db.execute(
                "UPDATE pengaturan SET nama_toko = ?, alamat = ?, telepon = ?, catatan_struk = ? WHERE id = 1",
                (nama_toko, request.form.get("alamat", "").strip(), request.form.get("telepon", "").strip(), request.form.get("catatan_struk", "").strip()),
            )
            db.commit(); flash("Pengaturan toko berhasil disimpan.", "success")
        except ValueError as error:
            db.rollback(); flash(str(error), "danger")
        db.close(); return redirect(url_for("pengaturan"))
    setting = get_pengaturan(db); db.close()
    return render_template("pengaturan.html", setting=setting)


@app.route("/laporan/cetak")
def laporan_cetak():
    start = valid_date(request.args.get("mulai", "").strip()); end = valid_date(request.args.get("sampai", "").strip())
    if start and end and start > end:
        flash("Rentang tanggal tidak valid: tanggal awal melewati tanggal akhir.", "warning")
    clauses, params = [], []
    if start: clauses.append("date(tanggal_transaksi) >= ?"); params.append(start)
    if end: clauses.append("date(tanggal_transaksi) <= ?"); params.append(end)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    db = get_db_connection()
    # MATERI 9: JOIN untuk mencetak detail penjualan per transaksi.
    rows = db.execute(
        """SELECT t.kode_transaksi, t.tanggal_transaksi, t.diskon, t.total_harga, t.jumlah_bayar, t.kembalian,
        COUNT(d.id) AS jumlah_item, COALESCE(SUM(d.jumlah), 0) AS total_barang
        FROM transaksi t LEFT JOIN detail_transaksi d ON d.transaksi_id = t.id""" + where +
        " GROUP BY t.id ORDER BY t.tanggal_transaksi DESC, t.id DESC", params
    ).fetchall()
    ringkasan = db.execute(
        """SELECT COUNT(*) AS total_transaksi, COALESCE(SUM(total_harga), 0) AS pendapatan,
        COALESCE(SUM(diskon), 0) AS total_diskon FROM transaksi""" + where, params
    ).fetchone()
    setting = get_pengaturan(db); db.close()
    return render_template("laporan_cetak.html", rows=rows, ringkasan=ringkasan, start=start, end=end, setting=setting, printed_at=datetime.now().strftime("%d-%m-%Y %H:%M"))


@app.route("/backup")
def backup():
    files = sorted([p for p in BACKUP_DIR.iterdir() if p.is_file() and p.suffix == ".db"], key=lambda p: p.stat().st_mtime, reverse=True); return render_template("backup.html", files=files)


@app.post("/backup/create")
def backup_create():
    filename = "smartpos_backup_" + datetime.now().strftime("%Y%m%d_%H%M%S_%f") + ".db"; target = BACKUP_DIR / filename
    source = get_db_connection(); destination = sqlite3.connect(target)
    try: source.backup(destination); flash("Backup berhasil dibuat.", "success")
    finally: destination.close(); source.close()
    return redirect(url_for("backup"))


@app.get("/backup/download/<path:filename>")
def backup_download(filename):
    if Path(filename).name != filename or not filename.endswith(".db"): return "Nama file tidak valid", 400
    return send_from_directory(BACKUP_DIR, filename, as_attachment=True)


if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)
