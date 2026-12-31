from flask import Flask
from flask_cors import CORS
from dotenv import load_dotenv

from .config import get_config
from .extensions import db, migrate, jwt

load_dotenv()


def create_app(config=None):
    app = Flask(__name__)
    app.config.from_object(config or get_config())

    db.init_app(app)
    migrate.init_app(app, db)
    jwt.init_app(app)

    from . import models  # noqa: F401 — register models on db.metadata for Alembic
    from .services import push  # noqa: F401 — listens for saved notifications
    from .cli import register_cli
    register_cli(app)
    CORS(app, origins=app.config["CORS_ORIGINS"], supports_credentials=True)

    from .api.v1.health import bp as health_bp
    from .api.v1.auth import bp as auth_bp
    from .api.v1.courses import bp as courses_bp
    from .api.v1.learning import bp as learning_bp
    from .api.v1.payment import bp as payment_bp
    from .api.v1.admin import bp as admin_bp
    from .api.v1.admin_video_reports import bp as admin_video_reports_bp
    from .api.v1.content import bp as content_bp
    from .api.v1.video import bp as video_bp
    from .api.v1.local_hls import bp as local_hls_bp
    from .api.v1.instructor import bp as instructor_bp
    from .api.v1.notifications import bp as notifications_bp
    from .api.v1.baytarian import bp as baytarian_bp
    from .api.v1.tools import bp as tools_bp
    from .api.v1.meta import bp as meta_bp
    app.register_blueprint(health_bp, url_prefix="/api/v1")
    app.register_blueprint(auth_bp, url_prefix="/api/v1/auth")
    app.register_blueprint(courses_bp, url_prefix="/api/v1")
    app.register_blueprint(learning_bp, url_prefix="/api/v1")
    app.register_blueprint(payment_bp, url_prefix="/api/v1")
    app.register_blueprint(content_bp, url_prefix="/api/v1")
    app.register_blueprint(video_bp, url_prefix="/api/v1")
    app.register_blueprint(local_hls_bp, url_prefix="/api/v1")
    app.register_blueprint(instructor_bp, url_prefix="/api/v1/instructor")
    app.register_blueprint(notifications_bp, url_prefix="/api/v1")
    app.register_blueprint(baytarian_bp, url_prefix="/api/v1")
    app.register_blueprint(tools_bp, url_prefix="/api/v1")
    app.register_blueprint(meta_bp, url_prefix="/api/v1")
    app.register_blueprint(admin_bp, url_prefix="/api/v1/admin")
    app.register_blueprint(admin_video_reports_bp, url_prefix="/api/v1/admin/video-reports")
    # Not under /api: nginx sends /blog/<slug> and /library/<slug> here so a shared link
    # carries its own preview card. See app/api/share.py.
    from .api.share import bp as share_bp
    app.register_blueprint(share_bp)

    return app
