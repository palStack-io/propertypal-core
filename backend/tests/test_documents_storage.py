"""Documents are stored in UPLOAD_FOLDER (the uploads volume) and served from it."""
import io
import os

from app import db
from app.models.document import Document


def _upload(client, headers, property_id, name='lease.pdf', body=b'%PDF-1.4 test'):
    return client.post('/api/documents/', headers=headers, data={
        'file': (io.BytesIO(body), name),
        'title': 'Lease',
        'category': 'legal',
        'property_id': str(property_id),
    }, content_type='multipart/form-data')


def test_upload_is_saved_in_the_upload_folder(app, client, make_user, make_property):
    user, headers = make_user()
    prop = make_property(user)

    res = _upload(client, headers, prop.id)
    assert res.status_code == 201
    url = res.get_json()['url']
    assert url.startswith(f'/uploads/documents/files/property_{prop.id}/')

    doc = Document.query.get(res.get_json()['id'])
    upload_root = os.path.abspath(app.config['UPLOAD_FOLDER'])
    assert os.path.abspath(doc.file_path).startswith(upload_root + os.sep)
    assert os.path.isfile(doc.file_path)

    # The URL maps onto the same file under /uploads/, which is what nginx serves.
    served = client.get(url)
    assert served.status_code == 200
    assert served.data == b'%PDF-1.4 test'


def test_download_and_list_use_the_stored_file(client, make_user, make_property):
    user, headers = make_user()
    prop = make_property(user)
    doc_id = _upload(client, headers, prop.id).get_json()['id']

    res = client.get(f'/api/documents/{doc_id}/download', headers=headers)
    assert res.status_code == 200
    assert res.data == b'%PDF-1.4 test'

    listed = client.get(f'/api/documents/?property_id={prop.id}', headers=headers).get_json()
    assert client.get(listed[0]['url']).status_code == 200


def _legacy_document(user, prop, legacy_root, name='old.pdf', write_file=True):
    folder = os.path.join(legacy_root, 'documents', 'files', f'property_{prop.id}')
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, name)
    if write_file:
        with open(path, 'wb') as fh:
            fh.write(b'old document')
    doc = Document(user_id=user.id, property_id=prop.id, title='Old', file_path=path,
                   file_type='application/pdf', file_size=12, category='legal')
    db.session.add(doc)
    db.session.commit()
    return doc


def test_legacy_documents_are_moved_into_the_upload_folder(app, client, tmp_path, make_user, make_property):
    from app.legacy_uploads import move_legacy_uploads

    user, headers = make_user()
    prop = make_property(user)
    legacy_root = str(tmp_path / 'old-image-uploads')
    doc = _legacy_document(user, prop, legacy_root)
    old_path = doc.file_path

    moved, updated = move_legacy_uploads(app, legacy_root=legacy_root, log=lambda *_: None)
    assert (moved, updated) == (1, 1)

    db.session.refresh(doc)
    assert not os.path.exists(old_path)
    assert doc.file_path == os.path.join(
        os.path.abspath(app.config['UPLOAD_FOLDER']), 'documents', 'files', f'property_{prop.id}', 'old.pdf')
    assert os.path.isfile(doc.file_path)

    res = client.get(f'/api/documents/{doc.id}/download', headers=headers)
    assert res.status_code == 200
    assert res.data == b'old document'

    # Running it again changes nothing.
    assert move_legacy_uploads(app, legacy_root=legacy_root, log=lambda *_: None) == (0, 0)


def test_rows_are_repointed_even_when_the_old_file_is_gone(app, tmp_path, make_user, make_property):
    """After a pull the old files are gone; they are copied back by hand into the volume."""
    from app.legacy_uploads import move_legacy_uploads

    user, _ = make_user()
    prop = make_property(user)
    legacy_root = str(tmp_path / 'old-image-uploads')
    doc = _legacy_document(user, prop, legacy_root, write_file=False)

    assert move_legacy_uploads(app, legacy_root=legacy_root, log=lambda *_: None) == (0, 1)
    db.session.refresh(doc)
    assert doc.file_path.startswith(os.path.abspath(app.config['UPLOAD_FOLDER']) + os.sep)


def test_an_existing_file_in_the_volume_is_not_overwritten(app, tmp_path, make_user, make_property):
    from app.legacy_uploads import move_legacy_uploads

    user, _ = make_user()
    prop = make_property(user)
    legacy_root = str(tmp_path / 'old-image-uploads')
    _legacy_document(user, prop, legacy_root, name='same.pdf')
    target = os.path.join(app.config['UPLOAD_FOLDER'], 'documents', 'files', f'property_{prop.id}', 'same.pdf')
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, 'wb') as fh:
        fh.write(b'rescued copy')

    moved, _ = move_legacy_uploads(app, legacy_root=legacy_root, log=lambda *_: None)
    assert moved == 0
    with open(target, 'rb') as fh:
        assert fh.read() == b'rescued copy'


def test_default_old_folder_is_inside_the_app_package(app):
    from app.legacy_uploads import default_legacy_root
    assert default_legacy_root(app) == os.path.join(app.root_path, 'uploads')
    assert os.path.abspath(default_legacy_root(app)) != os.path.abspath(app.config['UPLOAD_FOLDER'])


def test_rows_outside_the_old_folder_are_left_alone(app, tmp_path, make_user, make_property):
    """A path that only looks like the old folder (SQL wildcard characters) is not touched."""
    from app.legacy_uploads import move_legacy_uploads

    user, _ = make_user()
    prop = make_property(user)
    legacy_root = str(tmp_path / 'old_uploads')
    lookalike = str(tmp_path / 'oldXuploads' / 'doc.pdf')
    doc = Document(user_id=user.id, property_id=prop.id, title='Other', file_path=lookalike,
                   file_type='application/pdf', file_size=1, category='legal')
    db.session.add(doc)
    db.session.commit()

    assert move_legacy_uploads(app, legacy_root=legacy_root, log=lambda *_: None) == (0, 0)
    db.session.refresh(doc)
    assert doc.file_path == lookalike


def test_links_in_or_as_the_old_folder_are_not_followed(app, tmp_path, make_user, make_property):
    """entrypoint.sh leaves a linked old folder alone; the move does the same."""
    from app.legacy_uploads import move_legacy_uploads

    elsewhere = tmp_path / 'elsewhere'
    (elsewhere / 'documents').mkdir(parents=True)
    (elsewhere / 'documents' / 'keep.txt').write_text('not an upload')

    linked_root = tmp_path / 'linked-old-uploads'
    linked_root.symlink_to(elsewhere)
    assert move_legacy_uploads(app, legacy_root=str(linked_root), log=lambda *_: None)[0] == 0

    real_root = tmp_path / 'old-image-uploads'
    (real_root / 'documents').mkdir(parents=True)
    (real_root / 'documents' / 'link.txt').symlink_to(elsewhere / 'documents' / 'keep.txt')
    assert move_legacy_uploads(app, legacy_root=str(real_root), log=lambda *_: None)[0] == 0

    assert (elsewhere / 'documents' / 'keep.txt').read_text() == 'not an upload'
    assert not os.path.lexists(os.path.join(app.config['UPLOAD_FOLDER'], 'documents', 'keep.txt'))
    assert not os.path.lexists(os.path.join(app.config['UPLOAD_FOLDER'], 'documents', 'link.txt'))
