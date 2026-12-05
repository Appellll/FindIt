import os
import secrets
import uuid
from datetime import date
from functools import wraps

from flask import abort, flash, redirect, render_template, request, session, url_for, current_app
from sqlalchemy import func

from . import db
from .models import CATS, LOCS, Claim, Item, Notice, User

EXT = {"png", "jpg", "jpeg", "gif", "webp"}


def register(app):
    # ---------- bantuan ----------
    def current_user():
        uid = session.get("uid")
        u = db.session.get(User, uid) if uid else None
        return u if u and u.active else None

    def login_required(f):
        @wraps(f)
        def w(*a, **k):
            if not current_user():
                flash("Masuk dulu untuk melanjutkan.", "err")
                return redirect(url_for("login"))
            return f(*a, **k)
        return w

    def admin_required(f):
        @wraps(f)
        def w(*a, **k):
            u = current_user()
            if not u:
                flash("Masuk dulu untuk melanjutkan.", "err")
                return redirect(url_for("login"))
            if u.role != "admin":
                abort(403)
            return f(*a, **k)
        return w

    @app.before_request
    def csrf_protect():
        if request.method == "POST":
            tok = session.get("csrf")
            sent = request.form.get("_csrf", "")
            if not tok or not secrets.compare_digest(sent.encode(), tok.encode()):
                abort(400)

    @app.context_processor
    def inject():
        if "csrf" not in session:
            session["csrf"] = secrets.token_hex(16)
        u = current_user()
        unread = Notice.query.filter_by(user_id=u.id, read=False).count() if u and u.role != "admin" else 0
        return dict(me=u, unread=unread, csrf=session["csrf"], CATS=CATS, LOCS=LOCS, today=date.today().isoformat())

    # ---------- publik ----------
    @app.route("/")
    def home():
        return render_template(
            "home.html",
            lost=Item.query.filter_by(type="lost").count(),
            found=Item.query.filter_by(type="found").count(),
            done=Item.query.filter_by(status="resolved").count(),
            latest=Item.query.filter_by(status="open").order_by(Item.id.desc()).limit(3).all(),
        )

    @app.route("/items")
    def items():
        a = request.args
        q = Item.query
        if a.get("q"):
            like = "%" + a["q"] + "%"
            q = q.filter(db.or_(Item.name.ilike(like), Item.description.ilike(like)))
        for k in ("type", "category", "location"):
            if a.get(k):
                q = q.filter(getattr(Item, k) == a[k])
        p = q.order_by(Item.id.desc()).paginate(page=a.get("page", 1, type=int), per_page=9, error_out=False)
        return render_template("items.html", p=p, a=a)

    @app.route("/items/<int:item_id>")
    def item_show(item_id):
        item = db.get_or_404(Item, item_id)
        u = current_user()
        mine = bool(u and u.id == item.user_id)
        matches = item.matches() if (mine or (u and u.role == "admin")) else []
        my_claim = Claim.query.filter_by(item_id=item.id, user_id=u.id).first() if u else None
        return render_template("item_show.html", item=item, mine=mine, matches=matches, my_claim=my_claim)

    # ---------- autentikasi ----------
    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            u = User.query.filter_by(email=request.form.get("email", "").strip().lower()).first()
            if u and u.active and u.check_password(request.form.get("password", "")):
                session["uid"] = u.id
                nxt = request.args.get("next", "")
                if nxt.startswith("/") and not nxt.startswith("//"):
                    return redirect(nxt)
                return redirect(url_for("admin_index" if u.role == "admin" else "dashboard"))
            flash("Email atau kata sandi salah, atau akun diblokir.", "err")
        return render_template("login.html")

    @app.route("/register", methods=["GET", "POST"])
    def register_page():
        if request.method == "POST":
            f = request.form
            name, email, pw = f.get("name", "").strip(), f.get("email", "").strip().lower(), f.get("password", "")
            errs = []
            if not name: errs.append("Nama wajib diisi.")
            if "@" not in email: errs.append("Email tidak valid.")
            elif User.query.filter_by(email=email).first(): errs.append("Email sudah terdaftar.")
            if len(pw) < 6: errs.append("Kata sandi minimal 6 karakter.")
            if pw != f.get("password2", ""): errs.append("Ulangi kata sandi tidak sama.")
            if not errs:
                u = User(name=name, email=email)
                u.set_password(pw)
                db.session.add(u)
                db.session.commit()
                session["uid"] = u.id
                return redirect(url_for("dashboard"))
            for e in errs: flash(e, "err")
        return render_template("register.html")

    @app.post("/logout")
    def logout():
        session.pop("uid", None)
        return redirect(url_for("home"))

    # ---------- pengguna ----------
    @app.route("/report/<type_>", methods=["GET", "POST"])
    @login_required
    def report(type_):
        if type_ not in ("lost", "found"):
            abort(404)
        if request.method == "GET":
            return render_template("item_form.html", type_=type_, f={})
        f, u, errs = request.form, current_user(), []
        name, desc = f.get("name", "").strip(), f.get("description", "").strip()
        if not name: errs.append("Nama barang wajib diisi.")
        if not desc: errs.append("Deskripsi wajib diisi.")
        if f.get("category") not in CATS: errs.append("Kategori tidak valid.")
        if f.get("location") not in LOCS: errs.append("Lokasi tidak valid.")
        d = None
        try:
            d = date.fromisoformat(f.get("lost_date", ""))
            if d > date.today(): errs.append("Tanggal tidak boleh di masa depan.")
        except ValueError:
            errs.append("Tanggal tidak valid.")
        photo, ext = request.files.get("photo"), None
        if photo and photo.filename:
            ext = photo.filename.rsplit(".", 1)[-1].lower()
            if ext not in EXT: errs.append("Foto harus berupa gambar (png, jpg, gif, webp).")
        elif type_ == "found":
            errs.append("Foto wajib untuk laporan barang temuan.")
        if not errs and Item.query.filter(Item.user_id == u.id, Item.type == type_, Item.status == "open",
                                          func.lower(Item.name) == name.lower()).first():
            errs.append("Anda sudah punya laporan aktif dengan nama yang sama.")
        if errs:
            for e in errs: flash(e, "err")
            return render_template("item_form.html", type_=type_, f=f)
        fname = None
        if photo and photo.filename:
            fname = uuid.uuid4().hex + "." + ext
            photo.save(os.path.join(current_app.config["UPLOAD_DIR"], fname))
        item = Item(user_id=u.id, type=type_, name=name, category=f["category"], location=f["location"],
                    lost_date=d, description=desc, extra=f.get("extra", "").strip()[:255], photo=fname)
        db.session.add(item)
        db.session.commit()
        for m in item.matches()[:3]:
            Notice.send(u.id, "Kemungkinan cocok %d%%: %s." % (m["score"], m["item"].name))
            if m["item"].user_id != u.id:
                Notice.send(m["item"].user_id, "Laporan baru mungkin cocok %d%% dengan %s." % (m["score"], m["item"].name))
        db.session.commit()
        flash("Laporan terkirim.", "ok")
        return redirect(url_for("item_show", item_id=item.id))

    @app.post("/items/<int:item_id>/delete")
    @login_required
    def item_delete(item_id):
        item, u = db.get_or_404(Item, item_id), current_user()
        if item.user_id != u.id and u.role != "admin":
            abort(403)
        if item.photo:
            try: os.remove(os.path.join(current_app.config["UPLOAD_DIR"], item.photo))
            except OSError: pass
        db.session.delete(item)
        db.session.commit()
        flash("Laporan dihapus.", "ok")
        return redirect(url_for("admin_index" if u.role == "admin" else "dashboard"))

    @app.route("/dashboard")
    @login_required
    def dashboard():
        u = current_user()
        mine = Item.query.filter_by(user_id=u.id).order_by(Item.id.desc()).all()
        claims = Claim.query.filter_by(user_id=u.id).order_by(Claim.id.desc()).all()
        potential = sum(len(i.matches()) for i in mine if i.status == "open")
        return render_template("dashboard.html", mine=mine, claims=claims, potential=potential)

    @app.route("/notices")
    @login_required
    def notices():
        u = current_user()
        rows = Notice.query.filter_by(user_id=u.id).order_by(Notice.id.desc()).all()
        html = render_template("notices.html", rows=rows)
        Notice.query.filter_by(user_id=u.id, read=False).update({"read": True})
        db.session.commit()
        return html

    @app.route("/items/<int:item_id>/claim", methods=["GET", "POST"])
    @login_required
    def claim_new(item_id):
        item, u = db.get_or_404(Item, item_id), current_user()
        if item.type != "found" or item.status != "open" or item.user_id == u.id or u.role == "admin":
            abort(404)
        if request.method == "POST":
            info = request.form.get("info", "").strip()
            if len(info) < 10:
                flash("Tulis minimal 10 karakter agar admin bisa memverifikasi.", "err")
            elif Claim.query.filter_by(item_id=item.id, user_id=u.id).first():
                flash("Anda sudah mengajukan klaim untuk barang ini.", "err")
            else:
                db.session.add(Claim(item_id=item.id, user_id=u.id, info=info[:1000]))
                Notice.send(item.user_id, "Ada klaim baru untuk %s." % item.name)
                db.session.commit()
                flash("Klaim terkirim, menunggu admin.", "ok")
                return redirect(url_for("dashboard"))
        return render_template("claim_form.html", item=item)

    # ---------- admin ----------
    @app.route("/admin")
    @admin_required
    def admin_index():
        stats = [
            ("Pengguna", User.query.filter_by(role="user").count()),
            ("Laporan hilang", Item.query.filter_by(type="lost").count()),
            ("Laporan temuan", Item.query.filter_by(type="found").count()),
            ("Dikembalikan", Item.query.filter_by(status="resolved").count()),
            ("Klaim menunggu", Claim.query.filter_by(status="pending").count()),
            ("Klaim ditolak", Claim.query.filter_by(status="rejected").count()),
        ]
        by_cat = db.session.query(Item.category, func.count()).group_by(Item.category).order_by(func.count().desc()).all()
        by_loc = (db.session.query(Item.location, func.count()).filter(Item.type == "lost")
                  .group_by(Item.location).order_by(func.count().desc()).all())
        return render_template("admin_index.html", stats=stats, by_cat=by_cat, by_loc=by_loc,
                               items=Item.query.order_by(Item.id.desc()).all(),
                               users=User.query.filter_by(role="user").all())

    @app.post("/admin/users/<int:user_id>/toggle")
    @admin_required
    def toggle_user(user_id):
        u = db.get_or_404(User, user_id)
        if u.role == "admin":
            abort(403)
        u.active = not u.active
        db.session.commit()
        flash("Status pengguna diubah.", "ok")
        return redirect(url_for("admin_index"))

    @app.route("/admin/claims")
    @admin_required
    def admin_claims():
        return render_template("admin_claims.html", claims=Claim.query.order_by(Claim.id.desc()).all())

    @app.post("/admin/claims/<int:claim_id>")
    @admin_required
    def decide(claim_id):
        c = db.get_or_404(Claim, claim_id)
        status, reason = request.form.get("status"), request.form.get("reason", "").strip()
        if c.status != "pending" or status not in ("approved", "rejected") or not reason:
            flash("Isi alasan keputusan dulu.", "err")
            return redirect(url_for("admin_claims"))
        c.status, c.reason = status, reason[:255]
        if status == "approved":
            c.item.status = "resolved"
            for l in Item.query.filter_by(type="lost", user_id=c.user_id, status="open").all():
                if l.score(c.item) >= 50:
                    l.status = "resolved"
        Notice.send(c.user_id, "Klaim %s %s: %s" % (c.item.name, "disetujui" if status == "approved" else "ditolak", reason))
        db.session.commit()
        flash("Keputusan tersimpan.", "ok")
        return redirect(url_for("admin_claims"))
