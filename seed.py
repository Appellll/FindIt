"""Mengisi data contoh. PERINGATAN: menghapus semua data lama."""
from datetime import date, timedelta
from app import create_app, db
from app.models import User, Item, Claim, Notice

app = create_app()
with app.app_context():
    db.drop_all()
    db.create_all()
    admin = User(name="Admin", email="admin@findit.test", role="admin")
    rina = User(name="Rina", email="rina@findit.test")
    budi = User(name="Budi", email="budi@findit.test")
    for u in (admin, rina, budi):
        u.set_password("password")
        db.session.add(u)
    db.session.commit()
    d = lambda n: date.today() - timedelta(days=n)
    rows = [
        (rina, "lost", "iPhone 13 biru", "Elektronik", "Perpustakaan", 2, "HP warna biru casing bening, wallpaper pantai"),
        (budi, "found", "iPhone biru casing bening", "Elektronik", "Perpustakaan", 1, "Ditemukan di meja lantai 2, casing bening"),
        (budi, "found", "Dompet kulit coklat", "Dompet", "Kantin", 3, "Dompet coklat berisi kartu mahasiswa"),
        (rina, "lost", "Dompet coklat", "Dompet", "Kantin", 3, "Dompet kulit coklat isi KTM dan uang"),
        (budi, "lost", "Kunci motor Honda", "Aksesori", "Parkiran", 4, "Kunci dengan gantungan beruang"),
    ]
    for u, t, n, c, l, ago, desc in rows:
        db.session.add(Item(user_id=u.id, type=t, name=n, category=c, location=l, lost_date=d(ago), description=desc))
    db.session.commit()
    db.session.add(Claim(item_id=2, user_id=rina.id, info="Wallpaper pantai Kuta, ada stiker kecil di casing"))
    Notice.send(rina.id, "Ditemukan kecocokan untuk laporan iPhone 13 biru.")
    db.session.commit()
    print("Selesai. Login: admin@findit.test / rina@findit.test / budi@findit.test, kata sandi: password")
