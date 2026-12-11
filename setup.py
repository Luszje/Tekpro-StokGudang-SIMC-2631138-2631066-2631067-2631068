"""Buat admin pertama secara lokal atau lewat Bash PythonAnywhere."""
from getpass import getpass
from app import db, generate_password_hash
with db() as c:
    if c.execute("SELECT 1 FROM users WHERE role='admin'").fetchone():
        print('Admin sudah ada. Setup tidak mengubah akun.')
        raise SystemExit
    name = input('Username admin: ').strip()
    password = getpass('Kata sandi (minimal 8 karakter): ')
    if not name or len(password) < 8:
        raise SystemExit('Username/kata sandi tidak valid.')
    c.execute('INSERT INTO users(username,password,role) VALUES(?,?,?)', (name, generate_password_hash(password), 'admin'))
    c.execute("INSERT OR IGNORE INTO locations(name) VALUES('Gudang Utama')")
print('Selesai. Jalankan python app.py atau Reload di PythonAnywhere.')
