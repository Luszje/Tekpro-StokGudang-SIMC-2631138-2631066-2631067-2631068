"""Ruang Stok: Flask + SQLite. Jalankan setup.py dahulu."""
import os
import secrets
import sqlite3
import csv
import io
from functools import wraps
from datetime import timedelta
from flask import Flask, request, session, redirect, url_for, render_template, flash, abort, Response, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
from database import DATA, db, init_db
from stok import add_item, archive_product, change_stock, damaged_item, data_revision, integer, process_items, receive_transfer, record, show_history, show_stock, stock_in, stock_out, transfer_item
init_db()
keyfile = DATA / 'secret.key'
if not keyfile.exists():
    try:
        with keyfile.open('x') as key_file:
            key_file.write(secrets.token_hex(32))
        keyfile.chmod(0o600)
    except FileExistsError:
        pass
app = Flask(__name__)
app.secret_key = keyfile.read_text().strip()
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax', SESSION_COOKIE_SECURE=os.environ.get('HTTPS_ONLY') == '1', PERMANENT_SESSION_LIFETIME=timedelta(days=7), MAX_CONTENT_LENGTH=1024 * 1024)

@app.get('/api/revision')
def revision():
    if not session.get('user'):
        return (jsonify(error='Login diperlukan'), 401)
    with db() as connection:
        value = data_revision(connection)
    response = jsonify(revision=value)
    response.headers['Cache-Control'] = 'no-store'
    return response

@app.before_request
def csrf_check():
    session.setdefault('csrf', secrets.token_hex(32))
    if request.method == 'POST' and (not secrets.compare_digest(request.form.get('csrf', ''), session['csrf'])):
        abort(400)

def login_required(fn):

    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not session.get('user'):
            return redirect(url_for('login'))
        return fn(*args, **kwargs)
    return wrapped

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        with db() as connection:
            ip = request.remote_addr or 'unknown'
            connection.execute("DELETE FROM attempts WHERE created < strftime('%s','now')-900")
            if connection.execute('SELECT count(*) FROM attempts WHERE ip=?', (ip,)).fetchone()[0] >= 10:
                flash('Terlalu banyak percobaan. Coba lagi dalam 15 menit.', 'error')
                return (render_template('login.html'), 429)
            user = connection.execute('SELECT * FROM users WHERE username=?', (request.form.get('username', ''),)).fetchone()
            if user and check_password_hash(user['password'], request.form.get('password', '')):
                session.clear()
                session.update(user=user['id'], name=user['username'], role=user['role'], csrf=secrets.token_hex(32))
                session.permanent = True
                connection.execute('DELETE FROM attempts WHERE ip=?', (ip,))
                return redirect('/')
            connection.execute("INSERT INTO attempts VALUES(?,strftime('%s','now'))", (ip,))
            flash('Username atau kata sandi salah.', 'error')
    return render_template('login.html')

@app.post('/logout')
def logout():
    session.clear()
    return redirect('/login')
PAGES = {'dashboard': 'Dashboard', 'catalog': 'Katalog Produk', 'warehouse': 'Gudang', 'in': 'Barang Masuk', 'out': 'Barang Keluar', 'transfer': 'Relokasi Stok', 'history': 'Riwayat', 'damage': 'Barang Rusak', 'report': 'Laporan Konsolidasi', 'admin': 'Admin'}

def product_name(product):
    return product['name'].lower()

def product_quantity(product):
    return product['qty']

@app.route('/')
@app.route('/<page>')
@login_required
def home(page='dashboard'):
    if page not in PAGES:
        abort(404)
    if page == 'admin' and session['role'] != 'admin':
        abort(403)
    with db() as connection:
        locations = connection.execute('SELECT * FROM locations ORDER BY id').fetchall()
        location_id = request.args.get('loc', session.get('loc', locations[0]['id'] if locations else 0), type=int)
        if location_id not in [x['id'] for x in locations]:
            location_id = locations[0]['id'] if locations else 0
        session['loc'] = location_id
        products = show_stock(connection, location_id)
        keyword = request.args.get('q', '').lower()
        rows = []
        for product in products:
            matches = keyword in product['name'].lower() or keyword in product['barcode'].lower()
            if not matches:
                continue
            if request.args.get('low') and product['qty'] >= product['minimum']:
                continue
            rows.append(product)
        sort = request.args.get('sort', 'az')
        if sort == 'stock':
            rows = sorted(rows, key=product_quantity)
        elif sort == 'za':
            rows = sorted(rows, key=product_name, reverse=True)
        else:
            rows = sorted(rows, key=product_name)
        transfers = connection.execute('SELECT t.*,p.name,a.name asal,b.name tujuan FROM transfers t JOIN products p ON p.id=t.product JOIN locations a ON a.id=t.source JOIN locations b ON b.id=t.destination ORDER BY t.id DESC').fetchall()
        history = show_history(connection, location_id, 'Rusak' if page == 'damage' else None)
        archived = connection.execute('SELECT p.*,a.archived_at FROM products p JOIN product_archives a ON p.id=a.product ORDER BY p.name').fetchall() if session['role'] == 'admin' else []
        revision = data_revision(connection)
        users = connection.execute('SELECT id,username,role FROM users').fetchall() if page == 'admin' else []
    return render_template('main.html', page=page, revision=revision, archived=archived, title=PAGES[page], locations=locations, loc=location_id, products=products, product_data=[dict(product) for product in products], rows=rows, transfers=transfers, history=history, users=users, token=secrets.token_hex(24))

@app.post('/action/<action>')
@login_required
def action(action):
    form = request.form
    back = form.get('back', 'dashboard')
    back = back if back in PAGES else 'dashboard'
    try:
        with db() as connection:
            # Kunci transaksi agar dua perangkat tidak menulis stok bersamaan.
            # Jika ada kesalahan, blok ini membatalkan seluruh perubahan.
            connection.execute('BEGIN IMMEDIATE')
            if action in ['product', 'location', 'user', 'archive', 'restore'] and session['role'] != 'admin':
                abort(403)
            token = form.get('token', '')
            if len(token) < 20:
                raise ValueError('Form tidak valid. Muat ulang halaman.')
            if connection.execute('SELECT 1 FROM requests WHERE token=?', (token,)).fetchone():
                raise ValueError('Form ini sudah diproses. Muat ulang sebelum transaksi baru.')
            if action == 'product':
                add_item(connection, form.get('barcode', ''), form.get('name', ''), form.get('unit', 'pcs'), form.get('minimum', 10))
            elif action == 'archive':
                archive_product(connection, integer(form.get('product')), session['user'])
            elif action == 'restore':
                connection.execute('DELETE FROM product_archives WHERE product=?', (integer(form.get('product')),))
            elif action == 'location':
                if not form.get('name', '').strip():
                    raise ValueError('Nama gudang wajib diisi.')
                connection.execute('INSERT INTO locations(name) VALUES(?)', (form['name'].strip()[:100],))
            elif action == 'user':
                if len(form.get('password', '')) < 8 or not form.get('username', '').strip():
                    raise ValueError('Username wajib diisi, kata sandi minimal 8 karakter.')
                connection.execute('INSERT INTO users(username,password,role) VALUES(?,?,?)', (form['username'].strip(), generate_password_hash(form['password']), 'staf'))
            elif action == 'receive':
                receive_transfer(connection, integer(form.get('transfer')), form.get('qty'), session['user'])
            elif action in ['in', 'out', 'damage', 'transfer']:
                process_items(connection, action, form, session['user'], session['role'])
            else:
                abort(404)
            connection.execute('INSERT INTO requests VALUES(?)', (token,))
        if request.headers.get('Accept') == 'application/json':
            return jsonify(ok=True, token=secrets.token_hex(24))
        flash('Berhasil. Data dan perubahan stok sudah disimpan.', 'success')
    except (ValueError, TypeError, sqlite3.IntegrityError) as error:
        message = str(error) if isinstance(error, ValueError) else 'Data duplikat atau tidak valid. Periksa isian.'
        if request.headers.get('Accept') == 'application/json':
            return (jsonify(ok=False, error=message), 400)
        flash(message, 'error')
    return redirect(url_for('home', page=back))

@app.get('/export/consolidation.csv')
@login_required
def export():
    with db() as connection:
        rows = connection.execute('SELECT t.id,p.name,a.name asal,b.name tujuan,t.created,t.sent,t.received_at,t.received,t.received-t.sent selisih,t.status FROM transfers t JOIN products p ON p.id=t.product JOIN locations a ON a.id=t.source JOIN locations b ON b.id=t.destination ORDER BY t.id DESC').fetchall()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Batch', 'Produk', 'Asal', 'Tujuan', 'Dikirim', 'Jumlah kirim', 'Diterima', 'Jumlah terima', 'Selisih', 'Status'])
    for row in rows:
        writer.writerow(["'" + x if isinstance(x, str) and x.startswith(('=', '+', '-', '@')) else x for x in row])
    return Response('\ufeff' + output.getvalue(), mimetype='text/csv', headers={'Content-Disposition': 'attachment; filename=konsolidasi.csv'})
if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5000, debug=False)
