import os
from datetime import timedelta


class BaseConfig:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret")
    JWT_SECRET_KEY = os.environ.get("JWT_SECRET_KEY", SECRET_KEY)
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(minutes=15)
    JWT_REFRESH_TOKEN_EXPIRES = timedelta(days=30)
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", "postgresql://baytara:baytara@localhost:5432/baytara"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    CORS_ORIGINS = [
        o.strip() for o in os.environ.get("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()
    ]
    # InstaPay receipt uploads
    INSTAPAY_IMAGE_DIR = os.environ.get("INSTAPAY_IMAGE_DIR", "./instapay_image")
    # Baytarian verification documents (PDF/images)
    BAYTARIAN_DOC_DIR = os.environ.get("BAYTARIAN_DOC_DIR", "./baytarian_docs")
    # Public images uploaded from the Admin Portal (instructor photos, course covers)
    UPLOAD_IMAGE_DIR = os.environ.get("UPLOAD_IMAGE_DIR", "./uploads")
    # Self-hosted video: encrypted HLS packaged onto this machine (docs/SELF_HOSTED_VIDEO.md)
    LOCAL_VIDEO_DIR = os.environ.get("LOCAL_VIDEO_DIR", "./videos")
    # Book summaries (PDF). Outside the web root on purpose: the file is only ever handed
    # out by an endpoint that checks for an account.
    BOOK_DIR = os.environ.get("BOOK_DIR", "./books")
    # Video uploads need room; nginx caps the public request separately.
    MAX_CONTENT_LENGTH = int(os.environ.get("MAX_UPLOAD_MB", "4096")) * 1024 * 1024
    # Public site origin — used to build Fawaterak redirect + webhook URLs
    SITE_URL = os.environ.get("SITE_URL", "https://baytara.app")
    # The website shell nginx serves (its `root` + index.html). Shared article and book
    # links are answered from it with their own preview tags; see app/api/share.py.
    WEB_INDEX_HTML = os.environ.get("WEB_INDEX_HTML", "/var/www/baytara/index.html")
    # Meta Pixel + Conversions API (services/meta_events.py). The id is public; the token is
    # not, and lives only in the environment. Without it only the browser's pixel reports.
    META_PIXEL_ID = os.environ.get("META_PIXEL_ID", "")
    META_CAPI_TOKEN = os.environ.get("META_CAPI_TOKEN", "")
    # Phone notifications (services/push.py). The app id is public; the key is not, and lives
    # only in the environment. Without both, notifications stay in the bell only.
    ONESIGNAL_APP_ID = os.environ.get("ONESIGNAL_APP_ID", "")
    ONESIGNAL_API_KEY = os.environ.get("ONESIGNAL_API_KEY", "")
    # Video traffic page (services/video_traffic.py): the service percent added to Google's price,
    # and the ids of the accounts that see how the amount is made up. Environment only.
    VIDEO_TRAFFIC_PERCENT = os.environ.get("VIDEO_TRAFFIC_PERCENT", "")
    VIDEO_TRAFFIC_OWNERS = [
        int(i) for i in os.environ.get("VIDEO_TRAFFIC_OWNERS", "").split(",") if i.strip().isdigit()
    ]
    # Google Sign-In: OAuth client ids accepted as the ID-token audience
    # (web first, then Android/iOS). Empty list = Google sign-in is disabled and
    # the frontend hides the button.
    GOOGLE_OAUTH_CLIENT_IDS = [
        c.strip() for c in os.environ.get("GOOGLE_OAUTH_CLIENT_IDS", "").split(",") if c.strip()
    ]


class DevelopmentConfig(BaseConfig):
    DEBUG = True


class ProductionConfig(BaseConfig):
    DEBUG = False


def get_config():
    return ProductionConfig if os.environ.get("FLASK_ENV") == "production" else DevelopmentConfig
