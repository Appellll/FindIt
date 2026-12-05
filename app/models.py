import re
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash
from . import db

CATS = ["Elektronik", "Dompet", "Dokumen", "Aksesori", "Buku", "Pakaian", "Lainnya"]
LOCS = ["Perpustakaan", "Kantin", "Gedung A", "Gedung B", "Masjid", "Parkiran", "Lapangan"]


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), default="user", nullable=False)
    active = db.Column(db.Boolean, default=True, nullable=False)

    def set_password(self, pw):
        self.password_hash = generate_password_hash(pw)

    def check_password(self, pw):
        return check_password_hash(self.password_hash, pw)


def _tokens(s):
    return {w for w in re.split(r"\W+", (s or "").lower()) if len(w) > 2}


def _jaccard(a, b):
    a, b = _tokens(a), _tokens(b)
    if not a or not b:
        return 0
    return len(a & b) / len(a | b)


class Item(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    type = db.Column(db.String(10), nullable=False)  # lost | found
    name = db.Column(db.String(100), nullable=False)
    category = db.Column(db.String(30), nullable=False)
    location = db.Column(db.String(30), nullable=False)
    lost_date = db.Column(db.Date, nullable=False)
    description = db.Column(db.Text, nullable=False)
    extra = db.Column(db.String(255))
    photo = db.Column(db.String(120))
    status = db.Column(db.String(20), default="open", nullable=False)  # open | resolved
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    user = db.relationship("User")
    claims = db.relationship("Claim", cascade="all, delete-orphan")

    def score(self, o):
        """Skor 0-100: nama 30, kategori 20, lokasi 20, tanggal 15, deskripsi 15."""
        d = abs((self.lost_date - o.lost_date).days)
        s = (_jaccard(self.name, o.name) * 30
             + (20 if self.category == o.category else 0)
             + (20 if self.location == o.location else 0)
             + (15 if d <= 1 else 10 if d <= 3 else 5 if d <= 7 else 0)
             + _jaccard(self.description, o.description) * 15)
        return int(round(s))

    def matches(self):
        other = "found" if self.type == "lost" else "lost"
        rows = Item.query.filter_by(type=other, status="open").all()
        res = [{"item": o, "score": self.score(o)} for o in rows]
        return sorted([r for r in res if r["score"] >= 30], key=lambda r: -r["score"])


class Claim(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    item_id = db.Column(db.Integer, db.ForeignKey("item.id"), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    info = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), default="pending", nullable=False)  # pending | approved | rejected
    reason = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    item = db.relationship("Item", overlaps="claims")
    user = db.relationship("User")


class Notice(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    text = db.Column(db.String(255), nullable=False)
    read = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    @staticmethod
    def send(user_id, text):
        db.session.add(Notice(user_id=user_id, text=text))
