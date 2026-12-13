"""own_uploads.sh gives the uploads folder to the app user and never follows links.

entrypoint.sh runs it as root. Here it runs as the current user, which is
enough to check which entries it changes and which it leaves alone.
"""
import grp
import os
import pwd
import stat
import subprocess
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / 'own_uploads.sh'


def _run(folder):
    user = pwd.getpwuid(os.getuid()).pw_name
    group = grp.getgrgid(os.getgid()).gr_name
    return subprocess.run(['bash', str(SCRIPT), str(folder), user, group],
                          capture_output=True, text=True)


def _mode(path):
    return stat.S_IMODE(os.lstat(path).st_mode)


def test_files_already_owned_still_get_readable_modes(tmp_path):
    uploads = tmp_path / 'uploads'
    (uploads / 'documents').mkdir(parents=True)
    doc = uploads / 'documents' / 'deed.pdf'
    doc.write_text('deed')
    doc.chmod(0o600)
    (uploads / 'documents').chmod(0o700)

    res = _run(uploads)

    assert res.returncode == 0, res.stderr
    assert _mode(doc) == 0o644
    assert _mode(uploads / 'documents') == 0o755


def test_a_link_inside_the_folder_leaves_its_target_alone(tmp_path):
    outside = tmp_path / 'outside.txt'
    outside.write_text('not an upload')
    outside.chmod(0o600)
    uploads = tmp_path / 'uploads'
    uploads.mkdir()
    (uploads / 'link').symlink_to(outside)

    res = _run(uploads)

    assert res.returncode == 0, res.stderr
    assert _mode(outside) == 0o600
    assert os.path.islink(uploads / 'link')


def test_a_folder_that_is_itself_a_link_is_refused(tmp_path):
    real = tmp_path / 'elsewhere'
    real.mkdir()
    secret = real / 'secret.txt'
    secret.write_text('x')
    secret.chmod(0o600)
    uploads = tmp_path / 'uploads'
    uploads.symlink_to(real)

    res = _run(uploads)

    assert res.returncode != 0
    assert 'symbolic link' in res.stderr
    assert _mode(secret) == 0o600


def test_a_missing_folder_is_created(tmp_path):
    uploads = tmp_path / 'new' / 'uploads'
    assert _run(uploads).returncode == 0
    assert uploads.is_dir()
