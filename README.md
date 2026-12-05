# FindIt (Python / Flask, tanpa AWS)

Proyek utuh, tidak perlu ditimpa ke proyek lain.

## Cara menjalankan (Windows PowerShell)
```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python seed.py
python run.py
```
Buka http://127.0.0.1:5000

Di macOS/Linux, aktifkan venv dengan `source venv/bin/activate`.

## Akun demo (kata sandi: password)
- admin@findit.test (administrator)
- rina@findit.test, budi@findit.test (mahasiswa)

## Struktur
- `app/models.py`  : tabel User, Item, Claim, Notice + skor matching (`Item.score`)
- `app/routes.py`  : semua halaman dan aksi
- `app/templates/` : tampilan (Jinja2 + Tailwind CDN)
- `seed.py`        : isi data contoh (menghapus data lama)
- Database: SQLite `findit.db` (dibuat otomatis). Foto: `app/static/uploads/`.
