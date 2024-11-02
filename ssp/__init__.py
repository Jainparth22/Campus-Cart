import logging
import os
import secrets

from flask import Flask
from flask_bcrypt import Bcrypt
from flask_login import LoginManager
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect

db = SQLAlchemy()
bcrypt = Bcrypt()
csrf = CSRFProtect()
DB_NAME = "database.db"
ADMIN_EMAIL = "admin@campuscart.com"

logging.basicConfig(level=logging.INFO)


def _secret_key(app):
    """SECRET_KEY from the environment, else a random key kept in the ignored instance folder."""
    if os.environ.get("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    os.makedirs(app.instance_path, exist_ok=True)
    key_file = os.path.join(app.instance_path, "secret_key")
    try:
        with open(key_file, "x", encoding="utf-8") as handle:
            handle.write(secrets.token_hex(32))
    except FileExistsError:
        pass
    with open(key_file, encoding="utf-8") as handle:
        return handle.read().strip()


def ensure_admin(app):
    """Create the admin once. An existing admin is never changed."""
    from .models import Users

    if Users.query.filter_by(role_id=3).first():
        return
    password = os.environ.get("ADMIN_PASSWORD")
    generated = not password
    password = password or secrets.token_urlsafe(12)
    db.session.add(Users(
        name="Admin",
        email=ADMIN_EMAIL,
        password=bcrypt.generate_password_hash(password).decode("utf-8"),
        role_id=3,
        is_verified=True,
    ))
    db.session.commit()
    if generated:
        app.logger.warning("Admin %s created with a generated password: %s", ADMIN_EMAIL, password)


def create_app(config=None):
    app = Flask(__name__)
    app.config.update(
        SQLALCHEMY_DATABASE_URI=os.environ.get("DATABASE_URL", f"sqlite:///{DB_NAME}"),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        # Print files are private, so they live outside the static folder.
        UPLOAD_FOLDER=os.path.join(app.instance_path, "uploads"),
        MAX_CONTENT_LENGTH=5 * 1024 * 1024,
        SESSION_COOKIE_SAMESITE="Lax",
        REMEMBER_COOKIE_SAMESITE="Lax",
        REMEMBER_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE") == "1",
        REMEMBER_COOKIE_SECURE=os.environ.get("COOKIE_SECURE") == "1",
    )
    app.config.update(config or {})
    app.config.setdefault("SECRET_KEY", None)
    app.config["SECRET_KEY"] = app.config["SECRET_KEY"] or _secret_key(app)

    db.init_app(app)
    bcrypt.init_app(app)
    csrf.init_app(app)

    from .models import Users

    Migrate(app, db)

    from .auth import auth
    from .routes.admin import admin
    from .routes.files import files
    from .routes.ssp import ssp
    from .routes.student import student

    app.register_blueprint(auth, url_prefix="/")
    app.register_blueprint(admin, url_prefix="/admin")
    app.register_blueprint(student, url_prefix="/student")
    app.register_blueprint(ssp, url_prefix="/ssp")
    app.register_blueprint(files, url_prefix="/files")

    login_manager = LoginManager()
    login_manager.login_view = "auth.login"
    login_manager.login_message_category = "info"
    login_manager.init_app(app)

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(Users, int(user_id))

    with app.app_context():
        db.create_all()
        os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
        ensure_admin(app)

    return app
