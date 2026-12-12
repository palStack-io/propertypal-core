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
