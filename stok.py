"""Logika katalog dan transaksi. Mulai belajar dari stock_in() dan stock_out().

connection adalah koneksi database. Fungsi dipanggil di dalam transaksi
oleh app.py agar perubahan stok dan riwayat selalu disimpan bersama.
"""
import hashlib
import json

def integer(value, minimum=1):
    """Periksa bahwa jumlah merupakan bilangan bulat dalam batas yang diizinkan."""
    if isinstance(value, bool) or isinstance(value, float):
        raise ValueError('Jumlah harus berupa angka bulat.')
    try:
        number = int(value)
    except (ValueError, TypeError):
        raise ValueError('Jumlah harus berupa angka bulat.')
    if not minimum <= number <= 1000000:
        raise ValueError('Jumlah di luar batas yang diizinkan.')
    return number

def change_stock(connection, product, location, amount):
    """Ubah stok satu produk di satu lokasi. Stok tidak boleh negatif."""
    if not connection.execute('SELECT 1 FROM products WHERE id=? AND id NOT IN (SELECT product FROM product_archives)', (product,)).fetchone():
        raise ValueError('Produk tidak ditemukan.')
    if not connection.execute('SELECT 1 FROM locations WHERE id=?', (location,)).fetchone():
        raise ValueError('Lokasi tidak ditemukan.')
    connection.execute('INSERT OR IGNORE INTO stock VALUES(?,?,0)', (product, location))
    result = connection.execute('UPDATE stock SET qty=qty+? WHERE product=? AND location=? AND qty+?>=0', (amount, product, location, amount))
    if result.rowcount != 1:
        raise ValueError('Stok tidak cukup. Transaksi tidak disimpan.')

def add_item(connection, barcode, name, unit, minimum):
    """Tambahkan produk baru. Stok awalnya nol."""
    if not barcode.strip() or not name.strip() or (not unit.strip()):
        raise ValueError('Barcode, nama, dan satuan wajib diisi.')
    if connection.execute('SELECT 1 FROM products p JOIN product_archives a ON a.product=p.id WHERE p.barcode=?', (barcode.strip(),)).fetchone():
        raise ValueError('Barcode ini ada di Arsip Produk. Pulihkan produk melalui Katalog agar riwayat tetap tersambung.')
    connection.execute('INSERT INTO products(barcode,name,unit,minimum) VALUES(?,?,?,?)', (barcode.strip()[:100], name.strip()[:120], unit.strip()[:20], integer(minimum, 0)))

def archive_product(connection, product, actor):
    """Arsipkan produk tanpa menghapus riwayat transaksinya."""
    if not connection.execute('SELECT 1 FROM products WHERE id=?', (product,)).fetchone():
        raise ValueError('Produk tidak ditemukan.')
    if connection.execute('SELECT 1 FROM stock WHERE product=? AND qty>0', (product,)).fetchone():
        raise ValueError('Produk masih memiliki stok di salah satu gudang. Selesaikan transaksi stok dahulu; stok tidak dihapus otomatis.')
    if connection.execute("SELECT 1 FROM transfers WHERE product=? AND status='Dikirim'", (product,)).fetchone():
        raise ValueError('Produk masih dalam relokasi. Konfirmasi penerimaan dahulu.')
    connection.execute('INSERT OR IGNORE INTO product_archives(product,actor) VALUES(?,?)', (product, actor))

def data_revision(connection):
    """Buat penanda perubahan data untuk sinkronisasi antarperangkat."""
    values = []
    tables = ['products', 'product_archives', 'locations', 'stock', 'movements', 'transfers']
    for table in tables:
        rows = connection.execute('SELECT * FROM ' + table + ' ORDER BY 1')
        table_data = []
        for row in rows:
            table_data.append(tuple(row))
        values.append(table_data)
    return hashlib.sha256(json.dumps(values, ensure_ascii=False).encode()).hexdigest()

def record(connection, kind, product_id, source_id, destination_id, quantity, note, actor):
    """Simpan satu catatan riwayat transaksi."""
    connection.execute('INSERT INTO movements(kind,product,source,destination,qty,note,actor) VALUES(?,?,?,?,?,?,?)', (kind, product_id, source_id, destination_id, quantity, note[:500], actor))

def stock_in(connection, product_id, location_id, quantity, note, actor):
    """Validasi jumlah, tambah stok, lalu catat barang masuk."""
    quantity = integer(quantity)
    change_stock(connection, product_id, location_id, quantity)
    record(connection, 'Masuk', product_id, None, location_id, quantity, note, actor)

def stock_out(connection, product_id, location_id, quantity, note, actor):
    """Validasi jumlah, kurangi stok, lalu catat barang keluar."""
    quantity = integer(quantity)
    change_stock(connection, product_id, location_id, -quantity)
    record(connection, 'Keluar', product_id, location_id, None, quantity, note, actor)

def damaged_item(connection, product_id, location_id, quantity, note, actor):
    """Kurangi stok barang rusak dan simpan alasan kerusakannya."""
    if not note.strip():
        raise ValueError('Isi alasan kerusakan.')
    quantity = integer(quantity)
    change_stock(connection, product_id, location_id, -quantity)
    record(connection, 'Rusak', product_id, location_id, None, quantity, note, actor)

def transfer_item(connection, product_id, source_id, destination_id, quantity, note, actor):
    """Kurangi stok asal dan buat kiriman yang menunggu penerimaan."""
    quantity = integer(quantity)
    if str(source_id) == str(destination_id):
        raise ValueError('Gudang asal dan tujuan harus berbeda.')
    if not connection.execute('SELECT 1 FROM locations WHERE id=?', (destination_id,)).fetchone():
        raise ValueError('Tujuan tidak ditemukan.')
    change_stock(connection, product_id, source_id, -quantity)
    connection.execute('INSERT INTO transfers(product,source,destination,sent,note,sender) VALUES(?,?,?,?,?,?)', (product_id, source_id, destination_id, quantity, note[:500], actor))
    record(connection, 'Kirim relokasi', product_id, source_id, destination_id, quantity, note, actor)

def receive_transfer(connection, transfer_id, qty, actor):
    """Tambahkan jumlah yang benar-benar diterima ke gudang tujuan."""
    transfer = connection.execute('SELECT * FROM transfers WHERE id=?', (transfer_id,)).fetchone()
    if not transfer or transfer['status'] != 'Dikirim':
        raise ValueError('Relokasi sudah diterima atau tidak ditemukan.')
    quantity = integer(qty, 0)
    change_stock(connection, transfer['product'], transfer['destination'], quantity)
    connection.execute("UPDATE transfers SET received=?,received_at=datetime('now','+7 hours'),receiver=?,status='Diterima' WHERE id=?", (quantity, actor, transfer_id))
    if quantity:
        record(connection, 'Terima relokasi', transfer['product'], transfer['source'], transfer['destination'], quantity, 'Batch #' + str(transfer_id), actor)

def show_stock(connection, location_id):
    """Ambil daftar produk aktif beserta stok di lokasi yang dipilih."""
    return connection.execute('SELECT p.*,COALESCE(s.qty,0) qty FROM products p LEFT JOIN stock s ON p.id=s.product AND s.location=? WHERE p.id NOT IN (SELECT product FROM product_archives) ORDER BY p.name', (location_id,)).fetchall()

def show_history(connection, location_id, kind=None):
    """Ambil riwayat transaksi suatu lokasi, dari yang terbaru."""
    sql = "SELECT m.*,p.name,p.unit,u.username,COALESCE(a.name,'Supplier') asal,COALESCE(b.name,CASE WHEN m.kind='Rusak' THEN 'Barang rusak' ELSE 'Penjualan' END) tujuan FROM movements m JOIN products p ON p.id=m.product JOIN users u ON u.id=m.actor LEFT JOIN locations a ON a.id=m.source LEFT JOIN locations b ON b.id=m.destination WHERE (m.source=? OR m.destination=?)"
    args = [location_id, location_id]
    if kind:
        sql += ' AND m.kind=?'
        args.append(kind)
    return connection.execute(sql + ' ORDER BY m.id DESC', args).fetchall()

def process_items(connection, action, form, actor, role):
    """Proses daftar scan dalam satu transaksi database: semua berhasil atau semua dibatalkan."""
    if form.get('items'):
        items = json.loads(form['items'])
    else:
        items = [{'barcode': form.get('barcode', ''), 'qty': form.get('qty')}]
    if not isinstance(items, list) or not 1 <= len(items) <= 200:
        raise ValueError('Tambahkan 1–200 produk sebelum menyimpan.')
    seen = set()
    source_id = integer(form.get('location'))
    note = form.get('note', '')
    for item in items:
        if not isinstance(item, dict):
            raise ValueError('Daftar produk tidak valid.')
        code = str(item.get('barcode', '')).strip()
        if code in seen:
            raise ValueError('Barcode duplikat dalam daftar.')
        seen.add(code)
        product = connection.execute('SELECT id,name FROM products WHERE barcode=? AND id NOT IN (SELECT product FROM product_archives)', (code,)).fetchone()
        if not product:
            raise ValueError('Barcode ' + code + ' belum terdaftar. Tambahkan ke katalog dahulu.')
        name = str(item.get('name', product['name'])).strip()
        if not name or len(name) > 120:
            raise ValueError('Nama produk wajib diisi, maksimal 120 karakter.')
        original = str(item.get('original_name', product['name']))
        if name != original and original != product['name']:
            raise ValueError('Nama produk telah diubah di perangkat lain. Muat ulang sebelum mengubah nama lagi.')
        if name != original:
            if role != 'admin':
                raise ValueError('Hanya admin yang dapat mengubah nama katalog.')
            connection.execute('UPDATE products SET name=? WHERE id=?', (name, product['id']))
        quantity = item.get('qty')
        if action == 'transfer':
            transfer_item(connection, product['id'], source_id, integer(form.get('destination')), quantity, note, actor)
        elif action == 'in':
            stock_in(connection, product['id'], source_id, quantity, note, actor)
        elif action == 'out':
            stock_out(connection, product['id'], source_id, quantity, note, actor)
        elif action == 'damage':
            damaged_item(connection, product['id'], source_id, quantity, note, actor)
