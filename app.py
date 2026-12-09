"""Ruang Stok: Flask + SQLite. Jalankan setup.py dahulu."""
import os, secrets, sqlite3, csv, io, json, hashlib
from pathlib import Path
from functools import wraps
from datetime import timedelta
from flask import Flask, request, session, redirect, url_for, render_template, flash, abort, Response, jsonify
from werkzeug.security import generate_password_hash, check_password_hash

BASE = Path(__file__).resolve().parent
DATA = Path(os.environ.get('GUDANG_DATA', str(BASE / 'data')))
DATA.mkdir(parents=True, exist_ok=True)
keyfile = DATA / 'secret.key'
if not keyfile.exists():
    try:
        with keyfile.open('x') as f: f.write(secrets.token_hex(32))
        keyfile.chmod(0o600)
    except FileExistsError: pass
app = Flask(__name__)
app.secret_key = keyfile.read_text().strip()
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax',
    SESSION_COOKIE_SECURE=os.environ.get('HTTPS_ONLY') == '1', PERMANENT_SESSION_LIFETIME=timedelta(days=7), MAX_CONTENT_LENGTH=1024*1024)

def db():
    c = sqlite3.connect(DATA / 'gudang.db', timeout=20)
    c.row_factory = sqlite3.Row
    c.execute('PRAGMA foreign_keys=ON')
    return c

def init_db():
    with db() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL,password TEXT NOT NULL,role TEXT NOT NULL CHECK(role IN ('admin','staf')));
        CREATE TABLE IF NOT EXISTS locations(id INTEGER PRIMARY KEY,name TEXT UNIQUE NOT NULL);
        CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY,barcode TEXT UNIQUE NOT NULL,name TEXT NOT NULL,unit TEXT NOT NULL,minimum INTEGER NOT NULL DEFAULT 10 CHECK(minimum>=0));
        CREATE TABLE IF NOT EXISTS stock(product INTEGER REFERENCES products(id),location INTEGER REFERENCES locations(id),qty INTEGER NOT NULL DEFAULT 0 CHECK(qty>=0),PRIMARY KEY(product,location));
        CREATE TABLE IF NOT EXISTS movements(id INTEGER PRIMARY KEY,created TEXT DEFAULT(datetime('now','+7 hours')),kind TEXT NOT NULL,product INTEGER REFERENCES products(id),source INTEGER REFERENCES locations(id),destination INTEGER REFERENCES locations(id),qty INTEGER NOT NULL CHECK(qty>0),note TEXT,actor INTEGER REFERENCES users(id));
        CREATE TABLE IF NOT EXISTS transfers(id INTEGER PRIMARY KEY,product INTEGER REFERENCES products(id),source INTEGER REFERENCES locations(id),destination INTEGER REFERENCES locations(id),sent INTEGER CHECK(sent>0),received INTEGER,created TEXT DEFAULT(datetime('now','+7 hours')),received_at TEXT,sender INTEGER REFERENCES users(id),receiver INTEGER REFERENCES users(id),status TEXT DEFAULT 'Dikirim',note TEXT);
        CREATE TABLE IF NOT EXISTS requests(token TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS product_archives(product INTEGER PRIMARY KEY REFERENCES products(id),archived_at TEXT DEFAULT(datetime('now','+7 hours')),actor INTEGER REFERENCES users(id));
        CREATE TABLE IF NOT EXISTS attempts(ip TEXT,created INTEGER);
        ''')
init_db()

def integer(value, minimum=1):
    if isinstance(value,bool) or isinstance(value,float): raise ValueError('Jumlah harus berupa angka bulat.')
    try: number = int(value)
    except (ValueError, TypeError): raise ValueError('Jumlah harus berupa angka bulat.')
    if not minimum <= number <= 1000000: raise ValueError('Jumlah di luar batas yang diizinkan.')
    return number

def change_stock(c, product, location, amount):
    if not c.execute('SELECT 1 FROM products WHERE id=? AND id NOT IN (SELECT product FROM product_archives)',(product,)).fetchone(): raise ValueError('Produk tidak ditemukan.')
    if not c.execute('SELECT 1 FROM locations WHERE id=?',(location,)).fetchone(): raise ValueError('Lokasi tidak ditemukan.')
    c.execute('INSERT OR IGNORE INTO stock VALUES(?,?,0)',(product,location))
    cur = c.execute('UPDATE stock SET qty=qty+? WHERE product=? AND location=? AND qty+?>=0',(amount,product,location,amount))
    if cur.rowcount != 1: raise ValueError('Stok tidak cukup. Transaksi tidak disimpan.')

def add_item(c, barcode, name, unit, minimum):
    if not barcode.strip() or not name.strip() or not unit.strip(): raise ValueError('Barcode, nama, dan satuan wajib diisi.')
    if c.execute('SELECT 1 FROM products p JOIN product_archives a ON a.product=p.id WHERE p.barcode=?',(barcode.strip(),)).fetchone(): raise ValueError('Barcode ini ada di Arsip Produk. Pulihkan produk melalui Katalog agar riwayat tetap tersambung.')
    c.execute('INSERT INTO products(barcode,name,unit,minimum) VALUES(?,?,?,?)',(barcode.strip()[:100],name.strip()[:120],unit.strip()[:20],integer(minimum,0)))

def archive_product(c, product, actor):
    if not c.execute('SELECT 1 FROM products WHERE id=?',(product,)).fetchone(): raise ValueError('Produk tidak ditemukan.')
    if c.execute('SELECT 1 FROM stock WHERE product=? AND qty>0',(product,)).fetchone(): raise ValueError('Produk masih memiliki stok di salah satu gudang. Selesaikan transaksi stok dahulu; stok tidak dihapus otomatis.')
    if c.execute("SELECT 1 FROM transfers WHERE product=? AND status='Dikirim'",(product,)).fetchone(): raise ValueError('Produk masih dalam relokasi. Konfirmasi penerimaan dahulu.')
    c.execute('INSERT OR IGNORE INTO product_archives(product,actor) VALUES(?,?)',(product,actor))

def data_revision(c):
    # All views share these tables. No credentials are included in the revision.
    values=[list(map(tuple,c.execute('SELECT * FROM '+table+' ORDER BY 1'))) for table in ['products','product_archives','locations','stock','movements','transfers']]
    return hashlib.sha256(json.dumps(values,ensure_ascii=False).encode()).hexdigest()

@app.get('/api/revision')
def revision():
    if not session.get('user'): return jsonify(error='Login diperlukan'),401
    with db() as c: value=data_revision(c)
    response=jsonify(revision=value);response.headers['Cache-Control']='no-store';return response

def record(c,kind,p,src,dst,q,note,actor):
    c.execute('INSERT INTO movements(kind,product,source,destination,qty,note,actor) VALUES(?,?,?,?,?,?,?)',(kind,p,src,dst,q,note[:500],actor))

def stock_in(c,p,loc,q,note,actor):
    q=integer(q);change_stock(c,p,loc,q);record(c,'Masuk',p,None,loc,q,note,actor)

def stock_out(c,p,loc,q,note,actor):
    q=integer(q);change_stock(c,p,loc,-q);record(c,'Keluar',p,loc,None,q,note,actor)

def damaged_item(c,p,loc,q,note,actor):
    if not note.strip(): raise ValueError('Isi alasan kerusakan.')
    q=integer(q);change_stock(c,p,loc,-q);record(c,'Rusak',p,loc,None,q,note,actor)

def transfer_item(c,p,src,dst,q,note,actor):
    q=integer(q)
    if str(src)==str(dst): raise ValueError('Gudang asal dan tujuan harus berbeda.')
    if not c.execute('SELECT 1 FROM locations WHERE id=?',(dst,)).fetchone(): raise ValueError('Tujuan tidak ditemukan.')
    change_stock(c,p,src,-q)
    c.execute('INSERT INTO transfers(product,source,destination,sent,note,sender) VALUES(?,?,?,?,?,?)',(p,src,dst,q,note[:500],actor))
    record(c,'Kirim relokasi',p,src,dst,q,note,actor)

def receive_transfer(c, tid, qty, actor):
    t=c.execute('SELECT * FROM transfers WHERE id=?',(tid,)).fetchone()
    if not t or t['status']!='Dikirim': raise ValueError('Relokasi sudah diterima atau tidak ditemukan.')
    q=integer(qty,0)
    change_stock(c,t['product'],t['destination'],q)
    c.execute("UPDATE transfers SET received=?,received_at=datetime('now','+7 hours'),receiver=?,status='Diterima' WHERE id=?",(q,actor,tid))
    if q: record(c,'Terima relokasi',t['product'],t['source'],t['destination'],q,'Batch #'+str(tid),actor)

def show_stock(c,loc):
    return c.execute('SELECT p.*,COALESCE(s.qty,0) qty FROM products p LEFT JOIN stock s ON p.id=s.product AND s.location=? WHERE p.id NOT IN (SELECT product FROM product_archives) ORDER BY p.name',(loc,)).fetchall()

def show_history(c,loc,kind=None):
    sql='''SELECT m.*,p.name,p.unit,u.username,COALESCE(a.name,'Supplier') asal,COALESCE(b.name,CASE WHEN m.kind='Rusak' THEN 'Barang rusak' ELSE 'Penjualan' END) tujuan FROM movements m JOIN products p ON p.id=m.product JOIN users u ON u.id=m.actor LEFT JOIN locations a ON a.id=m.source LEFT JOIN locations b ON b.id=m.destination WHERE (m.source=? OR m.destination=?)'''
    args=[loc,loc]
    if kind: sql+=' AND m.kind=?';args.append(kind)
    return c.execute(sql+' ORDER BY m.id DESC',args).fetchall()

@app.before_request
def csrf_check():
    session.setdefault('csrf',secrets.token_hex(32))
    if request.method=='POST' and not secrets.compare_digest(request.form.get('csrf',''),session['csrf']): abort(400)

def login_required(fn):
    @wraps(fn)
    def wrapped(*args,**kwargs):
        if not session.get('user'): return redirect(url_for('login'))
        return fn(*args,**kwargs)
    return wrapped

@app.route('/login',methods=['GET','POST'])
def login():
    if request.method=='POST':
        with db() as c:
            ip=request.remote_addr or 'unknown'
            c.execute("DELETE FROM attempts WHERE created < strftime('%s','now')-900")
            if c.execute('SELECT count(*) FROM attempts WHERE ip=?',(ip,)).fetchone()[0]>=10:
                flash('Terlalu banyak percobaan. Coba lagi dalam 15 menit.','error');return render_template('login.html'),429
            u=c.execute('SELECT * FROM users WHERE username=?',(request.form.get('username',''),)).fetchone()
            if u and check_password_hash(u['password'],request.form.get('password','')):
                session.clear();session.update(user=u['id'],name=u['username'],role=u['role'],csrf=secrets.token_hex(32));session.permanent=True
                c.execute('DELETE FROM attempts WHERE ip=?',(ip,));return redirect('/')
            c.execute("INSERT INTO attempts VALUES(?,strftime('%s','now'))",(ip,));flash('Username atau kata sandi salah.','error')
    return render_template('login.html')

@app.post('/logout')
def logout():
    session.clear();return redirect('/login')

PAGES={'dashboard':'Dashboard','catalog':'Katalog Produk','in':'Barang Masuk','out':'Barang Keluar','transfer':'Relokasi Stok','history':'Riwayat','damage':'Barang Rusak','report':'Laporan Konsolidasi','admin':'Admin'}

@app.route('/')
@app.route('/<page>')
@login_required
def home(page='dashboard'):
    if page not in PAGES: abort(404)
    if page=='admin' and session['role']!='admin': abort(403)
    with db() as c:
        locations=c.execute('SELECT * FROM locations ORDER BY id').fetchall()
        loc=request.args.get('loc',session.get('loc',locations[0]['id'] if locations else 0),type=int)
        if loc not in [x['id'] for x in locations]: loc=locations[0]['id'] if locations else 0
        session['loc']=loc
        products=show_stock(c,loc)
        q=request.args.get('q','').lower();rows=[p for p in products if q in p['name'].lower() or q in p['barcode'].lower()]
        if request.args.get('low'): rows=[p for p in rows if p['qty']<p['minimum']]
        sort=request.args.get('sort','az');rows=sorted(rows,key=lambda p:p['qty'] if sort=='stock' else p['name'].lower(),reverse=sort=='za')
        transfers=c.execute('''SELECT t.*,p.name,a.name asal,b.name tujuan FROM transfers t JOIN products p ON p.id=t.product JOIN locations a ON a.id=t.source JOIN locations b ON b.id=t.destination ORDER BY t.id DESC''').fetchall()
        history=show_history(c,loc,'Rusak' if page=='damage' else None)
        archived=c.execute('SELECT p.*,a.archived_at FROM products p JOIN product_archives a ON p.id=a.product ORDER BY p.name').fetchall() if session['role']=='admin' else []
        revision=data_revision(c)
        users=c.execute('SELECT id,username,role FROM users').fetchall() if page=='admin' else []
    return render_template('main.html',page=page,revision=revision,archived=archived,title=PAGES[page],locations=locations,loc=loc,products=products,product_data=[dict(p) for p in products],rows=rows,transfers=transfers,history=history,users=users,token=secrets.token_hex(24))

@app.post('/action/<action>')
@login_required
def action(action):
    f=request.form;back=f.get('back','dashboard');back=back if back in PAGES else 'dashboard'
    try:
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            if action in ['product','location','user','archive','restore'] and session['role']!='admin': abort(403)
            token=f.get('token','')
            if len(token)<20: raise ValueError('Form tidak valid. Muat ulang halaman.')
            if c.execute('SELECT 1 FROM requests WHERE token=?',(token,)).fetchone(): raise ValueError('Form ini sudah diproses. Muat ulang sebelum transaksi baru.')
            if action=='product': add_item(c,f.get('barcode',''),f.get('name',''),f.get('unit','pcs'),f.get('minimum',10))
            elif action=='archive': archive_product(c,integer(f.get('product')),session['user'])
            elif action=='restore': c.execute('DELETE FROM product_archives WHERE product=?',(integer(f.get('product')),))
            elif action=='location':
                if not f.get('name','').strip(): raise ValueError('Nama gudang wajib diisi.')
                c.execute('INSERT INTO locations(name) VALUES(?)',(f['name'].strip()[:100],))
            elif action=='user':
                if len(f.get('password',''))<8 or not f.get('username','').strip(): raise ValueError('Username wajib diisi, kata sandi minimal 8 karakter.')
                c.execute('INSERT INTO users(username,password,role) VALUES(?,?,?)',(f['username'].strip(),generate_password_hash(f['password']),'staf'))
            elif action=='receive': receive_transfer(c,integer(f.get('transfer')),f.get('qty'),session['user'])
            elif action in ['in','out','damage','transfer']:
                items=json.loads(f['items']) if f.get('items') else [{'barcode':f.get('barcode',''), 'qty':f.get('qty')}]
                if not isinstance(items,list) or not 1<=len(items)<=200: raise ValueError('Tambahkan 1–200 produk sebelum menyimpan.')
                seen=set()
                src=integer(f.get('location'));note=f.get('note','');actor=session['user']
                for item in items:
                    if not isinstance(item,dict): raise ValueError('Daftar produk tidak valid.')
                    code=str(item.get('barcode','')).strip()
                    if code in seen: raise ValueError('Barcode duplikat dalam daftar.')
                    seen.add(code)
                    p=c.execute('SELECT id,name FROM products WHERE barcode=? AND id NOT IN (SELECT product FROM product_archives)',(code,)).fetchone()
                    if not p: raise ValueError('Barcode '+code+' belum terdaftar. Tambahkan ke katalog dahulu.')
                    name=str(item.get('name',p['name'])).strip()
                    if not name or len(name)>120: raise ValueError('Nama produk wajib diisi, maksimal 120 karakter.')
                    original=str(item.get('original_name',p['name']))
                    if name!=original and original!=p['name']: raise ValueError('Nama produk telah diubah di perangkat lain. Muat ulang sebelum mengubah nama lagi.')
                    if name!=original:
                        if session['role']!='admin': raise ValueError('Hanya admin yang dapat mengubah nama katalog.')
                        c.execute('UPDATE products SET name=? WHERE id=?',(name,p['id']))
                    q=item.get('qty')
                    if action=='transfer': transfer_item(c,p['id'],src,integer(f.get('destination')),q,note,actor)
                    else: {'in':stock_in,'out':stock_out,'damage':damaged_item}[action](c,p['id'],src,q,note,actor)
            else: abort(404)
            c.execute('INSERT INTO requests VALUES(?)',(token,))
        if request.headers.get('Accept')=='application/json':
            return jsonify(ok=True, token=secrets.token_hex(24))
        flash('Berhasil. Data dan perubahan stok sudah disimpan.','success')
    except (ValueError,TypeError,sqlite3.IntegrityError) as e:
        message=str(e) if isinstance(e,ValueError) else 'Data duplikat atau tidak valid. Periksa isian.'
        if request.headers.get('Accept')=='application/json': return jsonify(ok=False,error=message),400
        flash(message,'error')
    return redirect(url_for('home',page=back))

@app.get('/export/consolidation.csv')
@login_required
def export():
    with db() as c:
        rows=c.execute('''SELECT t.id,p.name,a.name asal,b.name tujuan,t.created,t.sent,t.received_at,t.received,t.received-t.sent selisih,t.status FROM transfers t JOIN products p ON p.id=t.product JOIN locations a ON a.id=t.source JOIN locations b ON b.id=t.destination ORDER BY t.id DESC''').fetchall()
    out=io.StringIO();w=csv.writer(out);w.writerow(['Batch','Produk','Asal','Tujuan','Dikirim','Jumlah kirim','Diterima','Jumlah terima','Selisih','Status'])
    for r in rows: w.writerow([("'"+x if isinstance(x,str) and x.startswith(('=','+','-','@')) else x) for x in r])
    return Response('\ufeff'+out.getvalue(),mimetype='text/csv',headers={'Content-Disposition':'attachment; filename=konsolidasi.csv'})

if __name__=='__main__': app.run(host='127.0.0.1',port=5000,debug=False)
