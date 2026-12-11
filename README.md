# Ruang Stok

Aplikasi persediaan barang berbasis Python (Flask) dan SQLite, dengan tampilan
desktop dan HP serta pemindaian barcode/QR melalui kamera.

## Fitur
- Login admin dan staf.
- Katalog, pencarian, arsip dan pemulihan produk.
- Barang masuk, barang keluar, dan pencatatan barang rusak.
- Relokasi: kirim dari gudang asal, lalu konfirmasi jumlah aktual di tujuan.
- Riwayat, ringkasan stok, dan laporan selisih relokasi.
- Scan berulang menambah jumlah; jumlah juga dapat diisi manual.

## Mulai memahami Python

1. Baca `stok.py`, mulai dari `stock_in()` dan `stock_out()`.
   Keduanya memvalidasi jumlah, mengubah stok, lalu menyimpan riwayat.
2. Baca `damaged_item()`, `transfer_item()`, dan `receive_transfer()`.
3. Baca `database.py` untuk koneksi dan tabel SQLite.
4. Baca `app.py` untuk login, halaman, dan penghubung form dengan fungsi stok.

Konsepnya sama dengan latihan menu terminal: fungsi, variabel, `if/elif`,
perulangan, dan validasi. Pada website, data dari form/scan menggantikan `input()`;
halaman dan notifikasi menggantikan `print()`. SQLite menggantikan daftar data
sementara agar data tetap tersimpan dan dapat digunakan beberapa perangkat.

Parameter `connection` adalah koneksi database; `product_id` adalah ID produk;
`location_id` adalah ID gudang; `quantity` adalah jumlah; `note` adalah catatan;
`actor` adalah ID pengguna yang melakukan transaksi. ID berbeda dengan barcode.

Contoh alur barang masuk: browser mengirim barcode dan jumlah ke `app.py`,
`process_items()` mencari produk lalu memanggil `stock_in()`. Fungsi ini memeriksa
jumlah, menambah stok, dan mencatat riwayat. Seluruh daftar disimpan bersama:
jika satu barang gagal, seluruh perubahan transaksi dibatalkan.

## Jalankan di laptop

Gunakan Python 3.10 atau lebih baru. Buka terminal di folder yang berisi `app.py`.

```bash
python -m venv .venv
```

Windows PowerShell: `.venv\Scripts\Activate.ps1`

macOS/Linux: `source .venv/bin/activate`

```bash
python -m pip install -r requirements.txt
python setup.py
python app.py
```

Buka http://127.0.0.1:5000. `setup.py` meminta akun admin pertama dan tidak
menimpa admin yang sudah ada. Tambahkan produk dan lokasi dari aplikasi.

## Scan melalui HP

Buka alamat hosting HTTPS dan izinkan kamera. Kamera memakai ZXing yang
disertakan dalam `static/vendor/`. Setiap pemindaian baru menambah satu barang.
Keluarkan kode dari bingkai sekitar setengah detik sebelum scan unit berikutnya;
kode yang diam tidak dihitung terus-menerus. Input manual tetap tersedia.
Untuk HP, alamat HTTP lokal biasa tidak cukup untuk mengaktifkan kamera.

## Pembaruan PythonAnywhere

Versi ini menambahkan `stok.py` dan `database.py`. Unggah keduanya bersama
`app.py` dan `setup.py` yang diperbarui ke folder aplikasi yang sama.
Pertahankan `data/` agar akun, stok, riwayat, dan kunci sesi tidak hilang.
Tidak perlu membuat ulang database. Klik Reload pada tab Web sesudah pembaruan.

`wsgi.py` adalah contoh konfigurasi: sesuaikan `USERNAME` dan direktori proyek
dengan akun hosting. Website dijalankan melalui WSGI, bukan `python app.py`.

## File pendukung

- `templates/`: susunan halaman HTML.
- `static/style.css`: tampilan responsif.
- `static/app.js`: kamera, daftar scan, dan interaksi browser.
- `setup.py`: pembuatan admin pertama.
- `wsgi.py`: contoh penghubung PythonAnywhere.
- `requirements.txt`: dependensi Python.

Data operasional berada di `data/gudang.db`, kunci sesi di `data/secret.key`.
Keduanya tidak boleh dimasukkan ke GitHub publik. `.gitignore` sudah mengecualikannya.
Staf dapat mencatat transaksi di semua lokasi; versi ini belum membatasi staf per gudang.
