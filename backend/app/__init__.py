# app/__init__.py
from flask import Flask, send_from_directory, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_jwt_extended import JWTManager
from flask_cors import CORS
from flask_mail import Mail
from flask_migrate import Migrate
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from werkzeug.middleware.proxy_fix import ProxyFix
from config import Config
from urllib.parse import urlsplit
import os

# Initialize extensions outside create_app function
db = SQLAlchemy()
jwt = JWTManager()
migrate = Migrate()
mail = Mail()
# Rate limits for the sign-in, sign-up and reset endpoints. Counts are kept in
# memory per gunicorn worker; set RATELIMIT_STORAGE_URI (for example redis://...)
# to share them between workers or containers.
limiter = Limiter(key_func=get_remote_address, default_limits=[])

from app.utils.session_guard import init_session_guard  # noqa: E402
init_session_guard(jwt)

def auto_seed_demo():
    """Auto-seed demo accounts if DEMO_MODE is enabled and no users exist"""
    from app.models.user import User

    # Check if demo mode is enabled
    demo_mode = os.environ.get('DEMO_MODE', 'false').lower() == 'true'
    if not demo_mode:
        return

    # Check if users already exist
    user_count = User.query.count()
    if user_count > 0:
        print(f"Demo mode: {user_count} users already exist, skipping seed")
        return

    # Seed demo accounts
    print("Demo mode enabled: Seeding demo accounts...")
    try:
        from seed_demo_accounts import seed_demo_accounts
        count = seed_demo_accounts(silent=False)
        print(f"Demo mode: Created {count} demo accounts")
    except Exception as e:
        print(f"Demo mode: Failed to seed accounts - {str(e)}")

def safe_db_location(uri):
    """Describe a database URI for logs without its user name or password."""
    try:
        parts = urlsplit(uri or '')
    except ValueError:
        return 'unknown'
    if parts.hostname:
        port = f":{parts.port}" if parts.port else ''
        return f"{parts.scheme}://{parts.hostname}{port}{parts.path}"
    return parts.scheme or 'unknown'


PLACEHOLDER_SECRETS = {
    '', 'you-should-change-this-in-production', 'jwt-secret-key-change-in-production',
    'change-me-in-production', 'changeme', 'secret',
}


def _refuse_placeholder_secrets(app):
    """Stop a real install from signing sessions with a secret that is published in this repository."""
    if app.config.get('TESTING'):
        return
    local_dev = app.config.get('DEBUG') and os.environ.get('IN_DOCKER', '0') in ('', '0')
    if local_dev:
        return
    weak = [name for name in ('SECRET_KEY', 'JWT_SECRET_KEY')
            if str(app.config.get(name) or '').strip().lower() in PLACEHOLDER_SECRETS
            or str(app.config.get(name) or '').lower().startswith('change')
            or len(str(app.config.get(name) or '')) < 32]
    if weak:
        raise RuntimeError(
            f"{' and '.join(weak)} must be set to a long random value (openssl rand -hex 32). "
            "propertyPal will not start with an empty, short or published placeholder secret, "
            "because anyone could forge sign-in tokens with it. See README.md, Quick start."
        )


def create_app(config_class=Config):
    
    app = Flask(__name__)
    app.config.from_object(config_class)
    _refuse_placeholder_secrets(app)
    
    # Explicitly check and set SQLALCHEMY_DATABASE_URI from environment
    if os.environ.get('SQLALCHEMY_DATABASE_URI'):
        app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('SQLALCHEMY_DATABASE_URI')
        print(f"Using database from env: {safe_db_location(app.config['SQLALCHEMY_DATABASE_URI'])}")
    elif not app.config.get('SQLALCHEMY_DATABASE_URI'):
        # Fallback to a default if neither config nor env provides it
        app.config['SQLALCHEMY_DATABASE_URI'] = 'postgresql://propertypal:propertypal@db:5432/propertypal'
        print(f"Using default database: {safe_db_location(app.config['SQLALCHEMY_DATABASE_URI'])}")
    
    if os.environ.get('UPLOAD_FOLDER'):
        app.config['UPLOAD_FOLDER'] = os.environ.get('UPLOAD_FOLDER')
        print(f"Using upload folder from env: {app.config['UPLOAD_FOLDER']}")
    elif not app.config.get('UPLOAD_FOLDER'):
        app.config['UPLOAD_FOLDER'] = os.path.join(app.root_path, 'uploads')
        print(f"Using default upload folder: {app.config['UPLOAD_FOLDER']}")
        
    app.config.setdefault('RATELIMIT_STORAGE_URI', os.environ.get('RATELIMIT_STORAGE_URI', 'memory://'))

    # The client address comes from X-Forwarded-For, trusting only as many hops as
    # there are proxies in front of the backend (1 = the bundled nginx). Rate limits
    # are counted per address, so this must match the deployment.
    proxy_count = int(os.environ.get('TRUSTED_PROXY_COUNT', '1') or 0)
    if proxy_count > 0:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=proxy_count)

    app.url_map.strict_slashes = False
    # Initialize extensions with app
    db.init_app(app)
    jwt.init_app(app)
    limiter.init_app(app)
    from app.db_setup import MIGRATIONS_DIR
    migrate.init_app(app, db, directory=MIGRATIONS_DIR)
    
    # Correct CORS configuration - don't use both CORS(app) and @app.after_request
    '''CORS(app, resources={r"/api/*": {
    "origins": ["http://localhost:3000", "http://localhost:3001"],
    "supports_credentials": True,
    "allow_headers": ["Content-Type", "Authorization"],
    "methods": ["GET", "POST", "PUT", "DELETE", "OPTIONS"]
    }})'''

    allowed_origins = os.environ.get('CORS_ALLOWED_ORIGINS', 
                               'http://localhost:3000,http://127.0.0.1:3000,http://localhost:3002,http://frontend:3000')
    origins = allowed_origins.split(',')
    print(f"CORS allowing origins: {origins}")
    CORS(app, resources={r"/*": {
    "origins": origins,
    "supports_credentials": True,
    "allow_headers": ["Content-Type", "Authorization"],
    "expose_headers": ["Content-Type", "Authorization"],  # Add this line
    "methods": ["GET", "POST", "PUT", "DELETE", "OPTIONS"]
    }})
    mail.init_app(app)

    # Create upload directories - use the configured upload folder
    upload_documents_path = os.path.join(app.config['UPLOAD_FOLDER'], 'documents')
    upload_photos_path = os.path.join(app.config['UPLOAD_FOLDER'], 'documents/photos')
    
    os.makedirs(upload_documents_path, exist_ok=True)
    os.makedirs(upload_photos_path, exist_ok=True)
    
    @app.route('/uploads/<path:filename>')
    def serve_uploads(filename):
        """Serve an uploaded file when the backend runs without nginx (development).

        send_from_directory joins the name safely: anything that would resolve
        outside UPLOAD_FOLDER is a 404. In the Docker setup nginx serves
        /uploads/ itself and this route is never reached.
        """
        return send_from_directory(os.path.abspath(app.config['UPLOAD_FOLDER']), filename)

    @app.route('/health', methods=['GET'])
    def health_check():
        """Health check endpoint for container orchestration"""
        return jsonify({
            "status": "healthy",
            "app": "propertyPal",
            "server_type": "core",
            "version": "1.0.0",
            "db": "ok",
        }), 200



    # Register blueprints for API routes - PropertyPal Core (Single property, multi-user)
    from app.api.auth import auth_bp
    from app.api.properties import properties_bp
    from app.api.documents import documents_bp
    from app.api.maintenance import maintenance_bp
    from app.api.maintenance_checklist import checklist_bp
    from app.api.appliances import appliances_bp
    from app.api.projects import projects_bp
    from app.api.property_photos import property_photos_bp
    from app.api.finances import finances_bp
    from app.api.users import users_bp
    from app.api.settings import settings_bp
    from app.api.integrations import integrations_bp
    from app.api.modules import modules_bp
    from app.api.contractors import contractors_bp

    app.register_blueprint(auth_bp, url_prefix='/api/auth')
    app.register_blueprint(properties_bp, url_prefix='/api/properties')
    app.register_blueprint(documents_bp, url_prefix='/api/documents')
    app.register_blueprint(maintenance_bp, url_prefix='/api/maintenance')
    app.register_blueprint(checklist_bp)
    app.register_blueprint(appliances_bp, url_prefix='/api/appliances')
    app.register_blueprint(projects_bp, url_prefix='/api/projects')
    app.register_blueprint(property_photos_bp, url_prefix='/api/property_photos')
    app.register_blueprint(finances_bp, url_prefix='/api/finances')
    app.register_blueprint(users_bp, url_prefix='/api/users')
    app.register_blueprint(settings_bp, url_prefix='/api/settings')
    app.register_blueprint(integrations_bp, url_prefix='/api/integrations')
    app.register_blueprint(modules_bp, url_prefix='/api/modules')
    app.register_blueprint(contractors_bp, url_prefix='/api/contractors')

    # Auto-seed demo accounts if DEMO_MODE is enabled. entrypoint.sh seeds once,
    # after the migrations, and sets PROPERTYPAL_AUTO_SEED=0 for everything else.
    if os.environ.get('PROPERTYPAL_AUTO_SEED', '1') == '0':
        return app
    with app.app_context():
        try:
            auto_seed_demo()
        except Exception as e:
            print(f"Auto-seed error (non-fatal): {str(e)}")

    return app

