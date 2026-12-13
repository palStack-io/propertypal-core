"""The backend image runs its server as an unprivileged user."""
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent


def test_image_creates_the_app_user_and_owns_uploads():
    dockerfile = (BACKEND / 'Dockerfile').read_text()
    assert 'useradd' in dockerfile and 'propertypal' in dockerfile
    assert 'chown -R propertypal:propertypal /app/uploads' in dockerfile


def test_entrypoint_hands_over_uploads_then_drops_root():
    script = (BACKEND / 'entrypoint.sh').read_text()
    root_block = script[script.index('if [ "$(id -u)" = "0" ]'):]
    chown = root_block.index('own_uploads.sh')
    drop = root_block.index('exec setpriv --reuid="$APP_USER"')
    first_db_step = script.index('Waiting for PostgreSQL')
    # ownership is fixed before dropping, and both happen before any app work
    assert chown < drop
    assert script.index('exec setpriv') < first_db_step


def test_entrypoint_gives_the_app_user_its_own_home():
    # gunicorn keeps a control socket under $HOME; root's home is not writable
    script = (BACKEND / 'entrypoint.sh').read_text()
    assert 'export HOME=/home/propertypal' in script
    assert script.index('export HOME=/home/propertypal') < script.index('exec setpriv')


def test_entrypoint_uses_the_configured_upload_folder():
    script = (BACKEND / 'entrypoint.sh').read_text()
    assert 'UPLOADS=${UPLOAD_FOLDER:-/app/uploads}' in script


def test_root_never_runs_chown_or_chmod_itself():
    # Only own_uploads.sh does, and it skips symbolic links
    script = (BACKEND / 'entrypoint.sh').read_text()
    root_block = script[script.index('if [ "$(id -u)" = "0" ]'):script.index('exec setpriv')]
    assert 'chown' not in root_block.replace('own_uploads.sh', '')
    assert 'chmod' not in root_block
