"""Move documents saved by older versions into the upload volume.

Before this fix, uploaded documents were written to ``<app>/app/uploads`` inside
the container (``/app/app/uploads`` in the image) instead of ``UPLOAD_FOLDER``
(``/app/uploads``, the volume). Files there are lost whenever the container is
recreated, and nginx never sees them.

``move_legacy_uploads`` runs once at start-up (see entrypoint.sh). It moves any
files it finds in the old folder into ``UPLOAD_FOLDER`` and points every
document row that still names the old folder at the new one. Both steps are
safe to repeat. Rows are rewritten even when the old file is gone, so files
rescued by hand with ``docker compose cp`` (see the README) line up with their rows.
"""
import os
import shutil


def default_legacy_root(app):
    return os.path.join(app.root_path, 'uploads')


def move_legacy_uploads(app, legacy_root=None, log=print):
    """Return (files moved, rows updated)."""
    from app import db
    from app.models.document import Document

    legacy_root = os.path.abspath(legacy_root or default_legacy_root(app))
    new_root = os.path.abspath(app.config['UPLOAD_FOLDER'])
    if legacy_root == new_root:
        return 0, 0

    moved = 0
    # Symbolic links are not followed: a linked old folder, or a link inside it,
    # may point anywhere (entrypoint.sh leaves a linked folder alone too)
    if os.path.isdir(legacy_root) and not os.path.islink(legacy_root):
        for dirpath, _dirnames, filenames in os.walk(legacy_root):
            for name in filenames:
                source = os.path.join(dirpath, name)
                if os.path.islink(source):
                    log(f"Legacy upload is a symbolic link, left in place: {source}")
                    continue
                target = os.path.join(new_root, os.path.relpath(source, legacy_root))
                if os.path.exists(target):
                    log(f"Legacy upload already in place, left the old copy: {target}")
                    continue
                os.makedirs(os.path.dirname(target), exist_ok=True)
                shutil.move(source, target)
                moved += 1

    prefix = legacy_root + os.sep
    updated = 0
    # Compared in Python, not with SQL LIKE, so _ and % in a path are not wildcards
    for document in Document.query.all():
        if document.file_path and document.file_path.startswith(prefix):
            document.file_path = os.path.join(new_root, document.file_path[len(prefix):])
            updated += 1
    if updated:
        db.session.commit()

    if moved or updated:
        log(f"Moved {moved} legacy upload file(s) and updated {updated} document record(s) "
            f"from {legacy_root} to {new_root}")
    return moved, updated
