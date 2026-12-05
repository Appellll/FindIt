import os
from flask import Flask
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


def create_app():
    app = Flask(__name__)
    base = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    db_path = os.path.join(base, "findit.db").replace("\\", "/")
    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY", "ganti-ini-di-produksi"),
        SQLALCHEMY_DATABASE_URI="sqlite:///" + db_path,
        MAX_CONTENT_LENGTH=4 * 1024 * 1024,
        UPLOAD_DIR=os.path.join(app.root_path, "static", "uploads"),
    )
    os.makedirs(app.config["UPLOAD_DIR"], exist_ok=True)
    db.init_app(app)

    from .routes import register
    register(app)

    with app.app_context():
        db.create_all()
    return app
