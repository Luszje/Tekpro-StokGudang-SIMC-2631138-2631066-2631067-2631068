# Ruang Stok — Python sederhana

Aplikasi web Flask + SQLite, mengikuti palet hijau, Inter, sidebar dropdown,
kartu ringkasan, dan form dari desain GudangQR. Desktop dan smartphone memakai
aplikasi yang sama dengan layout responsif, bukan dua prototype terpisah.

## Menu
- Ringkasan: Dashboard.
- Data Utama: Katalog Produk (pencarian nama/barcode, urut nama/stok, filter minimum).
- Transaksi: Barang Masuk, Barang Keluar, Relokasi Stok.
- Laporan: Riwayat, Barang Rusak, Laporan Konsolidasi.
- Admin: tambah gudang/toko dan akun staf. Ikon pintu di samping akun untuk logout.

Tidak ada rak, opname, retur, laporan audit/bulanan, atau menu tambahan lainnya.
Produk baru dimulai dengan stok 0. Catat stok awal lewat Barang Masuk.

## Jalankan di laptop
Gunakan Python 3.10 atau lebih baru.

```bash
cd gudang_simple
python -m venv .venv
```
Windows: `.venv\Scripts\activate`
macOS/Linux: `source .venv/bin/activate`

```bash
pip install -r requirements.txt
python setup.py
python app.py
```
Buka http://127.0.0.1:5000. Setup meminta username dan password admin, tanpa
password default. Buat lokasi lain lewat Admin, lalu produk lewat Katalog.
`setup.py` aman dijalankan ulang: akun yang sudah ada tidak ditimpa.

## Hosting PythonAnywhere
Panduan resmi: https://help.pythonanywhere.com/pages/Flask/

1. Unggah ZIP melalui Files dan ekstrak lewat Bash console. Pastikan lokasi
   akhirnya `/home/USERNAME/gudang_simple/app.py`, bukan folder bertingkat dua.
2. Buat virtualenv dengan versi Python yang tersedia di akun. Contoh:

```bash
cd ~/gudang_simple
python3 -m venv ~/.virtualenvs/ruangstok
source ~/.virtualenvs/ruangstok/bin/activate
pip install -r requirements.txt
python setup.py
```

3. Web → Add a new web app → Manual configuration. Pilih versi Python yang sama
   dengan virtualenv. Bila mengubah web app lama, simpan dulu konfigurasi lamanya.
4. Isi Virtualenv: `/home/USERNAME/.virtualenvs/ruangstok`.
5. Buka file konfigurasi WSGI dari tab Web. Ganti dengan isi `wsgi.py` dalam ZIP,
   lalu ganti `USERNAME` sesuai username PythonAnywhere (huruf besar/kecil penting).
6. Source code / Working directory: `/home/USERNAME/gudang_simple`.
7. Bila menggunakan static mapping: URL `/static/` → directory
   `/home/USERNAME/gudang_simple/static`. Flask juga bisa melayaninya tanpa mapping.
8. Klik Reload, buka alamat HTTPS akunmu. Login menggunakan akun dari setup.py.
   Jangan menjalankan `python app.py` untuk melayani situs PythonAnywhere;
   server hosting memakai objek `application` dalam konfigurasi WSGI.
9. Jika bermasalah, buka error log di tab Web. Tidak ada file secret yang harus
   dibuat manual: aplikasi membuat `data/secret.key` otomatis.

ZIP ini belum diunggah/deploy ke akun hostingmu.

## Alur operasional
1. Pilih gudang aktif di kanan atas.
2. Barang masuk: Supplier → gudang; pilih barcode, jumlah, catatan, periksa,
   lalu Simpan transaksi. Stok bertambah.
3. Barang keluar: gudang → Penjualan; periksa lalu konfirmasi. Stok berkurang.
4. Relokasi: pilih gudang asal dan tujuan berbeda. Saat dikirim, stok asal
   berkurang dan status menjadi Dikirim (stok dalam perjalanan).
5. Di lokasi tujuan, buka Relokasi Stok → Penerimaan relokasi, isi jumlah aktual.
   Stok tujuan bertambah sesuai aktual, status menjadi Diterima. Nol diterima
   diperbolehkan untuk kiriman yang seluruhnya hilang.
6. Selisih kirim-terima masuk laporan konsolidasi yang sama di semua perangkat.
   Contoh: kirim 30, terima 28 → selisih -2. Status Dikirim belum dianggap selisih.
7. Barang rusak: wajib isi alasan; mengurangi stok lokasi dan menambah riwayat.
8. CSV konsolidasi tersedia; tombol Cetak / Simpan PDF memakai dialog cetak browser.

Staf boleh mencatat transaksi dan melihat semua lokasi/laporan. Hanya admin
boleh menambah produk, lokasi, dan staf. Ini bukan pembatasan staf per gudang.

## Scan dan batasan versi ini
- Scanner USB/Bluetooth mode keyboard: fokus pada Barcode. Atur scanner agar
  mengirim Enter. Barcode sama menambah ×1, ×2, dst; jumlah bisa diedit manual.
- Satu produk per transaksi. Selesaikan transaksi sebelum scan produk berbeda.
- Kamera memakai BarcodeDetector bawaan browser, tanpa CDN. Memerlukan HTTPS
  atau localhost dan izin kamera. Tidak semua browser mendukung API ini,
  terutama beberapa versi Safari/iPhone. Jika tidak tersedia, aplikasi memberi
  pesan dan tetap mendukung scanner keyboard atau input/pilihan barcode.
- Untuk menghindari hitungan ganda dari satu frame kamera, angkat barcode keluar
  dari bingkai sebelum memindai unit berikutnya.
- Bunyi/getar bergantung dukungan perangkat. Kamera fisik belum diuji di perangkat
  pengguna. Penerimaan relokasi memakai jumlah aktual manual pada versi ini.
- Tidak ada sinkronisasi offline. Semua perangkat harus membuka hosting yang sama.

## Struktur kode untuk belajar
- app.py: konfigurasi Flask, tabel SQLite, fungsi stok, login, dan route.
- setup.py: membuat admin pertama dan Gudang Utama.
- templates/: halaman Jinja/HTML.
- static/style.css: warna dan layout responsif.
- static/app.js: pemindai kamera/keyboard dan feedback jumlah.
- test_app.py: pengujian transaksi, hak akses, CSRF, dan duplikasi pengiriman form.

Fungsi Python utama: add_item(), stock_in(), stock_out(), transfer_item(),
damaged_item(), show_stock(), show_history(), receive_transfer().
Semua mutasi stok dibungkus transaksi SQLite; stok negatif ditolak dan kiriman
hanya bisa diterima sekali. Password di-hash; form dilindungi token CSRF.

## Data dan pembaruan
Data berada di `data/gudang.db`, kunci sesi di `data/secret.key`. Jangan unggah
folder data ke repositori publik. Untuk backup, hentikan sementara penulisan
transaksi, unduh kedua file dari Files PythonAnywhere, lalu lanjutkan penggunaan.
Saat update, ganti kode saja dan PERTAHANKAN folder data. Jangan membagikan
backup berisi data operasional bersama ZIP source.

## Uji
`python test_app.py` menggunakan database sementara, bukan database operasional.
Pengujian meliputi masuk/keluar/rusak, transfer 30 → terima 28, penolakan stok
negatif, penerimaan ganda, rendering seluruh menu, role staf, CSRF, dan submit ganda.

## Pembaruan scan HP — 3 Desember 2026
- Kamera memakai ZXing 0.1.5 yang disimpan lokal: barcode garis dan QR, tanpa ketergantungan CDN. Buka alamat HTTPS langsung di Safari/Chrome dan izinkan kamera.
- Transaksi menggunakan daftar barang. Setiap scan baru menambah 1, barcode sama digabung. Keluarkan kode dari bingkai sekitar setengah detik sebelum memindai unit berikutnya; kode yang diam tidak terus dihitung.
- Nama dan jumlah tampil pada setiap baris. Admin dapat mengganti nama (berlaku di seluruh katalog setelah simpan); semua staf dapat mengubah jumlah. Input manual dan scanner USB/Bluetooth tetap tersedia.
- Katalog: Scan katalog untuk pencarian, Scan di form tambah produk untuk mengisi barcode. Produk tidak dikenal menampilkan dialog pendaftaran.
- Penerimaan relokasi dimulai dari 0; scan kiriman menambah 1 hanya jika barcode sesuai. Jumlah manual tetap tersedia.
- Seluruh item dalam satu permintaan disimpan atomik. Jika ada stok tidak cukup, tidak ada stok atau nama yang berubah. Token mencegah penyimpanan berulang. Daftar tetap di layar bila validasi server gagal.
- Kamera HP fisik tetap perlu uji langsung; hasil baca bergantung fokus, cahaya dan kondisi barcode. Getar bergantung dukungan perangkat. Bunyi memerlukan interaksi pengguna.

## Hapus katalog dan sinkronisasi — 3 Desember 2026
- Admin: Katalog Produk → Hapus → konfirmasi. Produk dipindahkan ke Arsip Produk dan dapat dipulihkan dengan ID/barcode yang sama. Tidak ada penghapusan permanen riwayat.
- Penghapusan hanya diizinkan jika stok semua lokasi nol dan tidak ada relokasi berstatus Dikirim. Sistem menolak transaksi untuk produk yang sudah diarsipkan, termasuk dari halaman lama.
- Transaksi, stok, katalog, riwayat dan laporan konsolidasi membaca tabel database yang sama. Nama produk yang diperbarui tampil konsisten pada semua menu.
- Setelah simpan transaksi, halaman otomatis memuat data baru. Perangkat lain memeriksa perubahan setiap 15 detik saat halaman terlihat. Jika sedang mengisi form, muncul pemberitahuan; isian tidak ditimpa otomatis.
- Jika dua admin mengubah nama bersamaan, perubahan dari halaman lama ditolak agar tidak menimpa pembaruan terbaru.
