"""Penyimpanan data SQLite. Tidak berisi kode tampilan website."""
import os
import sqlite3
from pathlib import Path

BASE = Path(__file__).resolve().parent
DATA = Path(os.environ.get('GUDANG_DATA', str(BASE / 'data')))
DATA.mkdir(parents=True, exist_ok=True)

def db():
    """Buka koneksi SQLite dengan pemeriksaan relasi antartabel."""
    connection = sqlite3.connect(DATA / 'gudang.db', timeout=20)
    connection.row_factory = sqlite3.Row
    connection.execute('PRAGMA foreign_keys=ON')
    return connection

def init_db():
    """Buat tabel yang belum ada tanpa menghapus data lama."""
    with db() as connection:
        connection.executescript("""
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL,password TEXT NOT NULL,role TEXT NOT NULL CHECK(role IN ('admin','staf')));
        CREATE TABLE IF NOT EXISTS locations(id INTEGER PRIMARY KEY,name TEXT UNIQUE NOT NULL);
        CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY,barcode TEXT UNIQUE NOT NULL,name TEXT NOT NULL,unit TEXT NOT NULL,minimum INTEGER NOT NULL DEFAULT 10 CHECK(minimum>=0));
        CREATE TABLE IF NOT EXISTS stock(product INTEGER REFERENCES products(id),location INTEGER REFERENCES locations(id),qty INTEGER NOT NULL DEFAULT 0 CHECK(qty>=0),PRIMARY KEY(product,location));
        CREATE TABLE IF NOT EXISTS movements(id INTEGER PRIMARY KEY,created TEXT DEFAULT(datetime('now','+7 hours')),kind TEXT NOT NULL,product INTEGER REFERENCES products(id),source INTEGER REFERENCES locations(id),destination INTEGER REFERENCES locations(id),qty INTEGER NOT NULL CHECK(qty>0),note TEXT,actor INTEGER REFERENCES users(id));
        CREATE TABLE IF NOT EXISTS transfers(id INTEGER PRIMARY KEY,product INTEGER REFERENCES products(id),source INTEGER REFERENCES locations(id),destination INTEGER REFERENCES locations(id),sent INTEGER CHECK(sent>0),received INTEGER,created TEXT DEFAULT(datetime('now','+7 hours')),received_at TEXT,sender INTEGER REFERENCES users(id),receiver INTEGER REFERENCES users(id),status TEXT DEFAULT 'Dikirim',note TEXT);
        CREATE TABLE IF NOT EXISTS requests(token TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS product_archives(product INTEGER PRIMARY KEY REFERENCES products(id),archived_at TEXT DEFAULT(datetime('now','+7 hours')),actor INTEGER REFERENCES users(id));
        CREATE TABLE IF NOT EXISTS attempts(ip TEXT,created INTEGER);
                """)
