"""The backend's /uploads/ route serves files from UPLOAD_FOLDER and nothing else."""
import os

import pytest


@pytest.fixture
def stored_photo(app):
    folder = os.path.join(app.config['UPLOAD_FOLDER'], 'documents', 'photos', 'property_1')
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, 'front.jpg'), 'wb') as fh:
        fh.write(b'jpeg-bytes')
    return '/uploads/documents/photos/property_1/front.jpg'


@pytest.fixture
def outside_file(app):
    """A file next to the upload folder, which must never be served."""
    parent = os.path.dirname(app.config['UPLOAD_FOLDER'])
    path = os.path.join(parent, 'outside.txt')
    with open(path, 'w') as fh:
        fh.write('not an upload')
    return path


def test_serves_a_stored_upload(client, stored_photo):
    res = client.get(stored_photo)
    assert res.status_code == 200
    assert res.data == b'jpeg-bytes'


@pytest.mark.parametrize('path', [
    '/uploads/..%2foutside.txt',
    '/uploads/%2e%2e/outside.txt',
    '/uploads/documents/..%2f..%2foutside.txt',
])
def test_refuses_paths_outside_the_upload_folder(client, outside_file, path):
    res = client.get(path)
    assert res.status_code == 404
    assert b'not an upload' not in res.data


def test_refuses_absolute_paths(client, outside_file):
    res = client.get('/uploads//' + outside_file.lstrip('/'), follow_redirects=True)
    assert res.status_code == 404
    assert b'not an upload' not in res.data


def test_missing_upload_is_404(client):
    assert client.get('/uploads/documents/nothing-here.pdf').status_code == 404
