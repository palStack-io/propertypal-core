#!/bin/bash
# Give the uploads folder to the app user. entrypoint.sh runs this as root
# before it drops to that user.
#
#   own_uploads.sh <folder> <user> <group>
#
# Symbolic links are never followed or changed: a link inside the folder may
# point anywhere, and root must not touch what it points at. A folder that is
# itself a link is refused. Only entries that need it are changed, so a
# restart after the first one is quick.
set -euo pipefail

dir=$1
user=$2
group=$3

# "folder/" would resolve a link before the check below; drop trailing slashes
while [ "$dir" != "/" ] && [ "${dir%/}" != "$dir" ]; do
    dir=${dir%/}
done

if [ -L "$dir" ]; then
    echo "Refusing to start: the upload folder $dir is a symbolic link. Mount a real folder or volume there." >&2
    exit 1
fi
mkdir -p "$dir"

# -P: never follow links; ! -type l: never pass a link to chown or chmod
find -P "$dir" ! -type l \( ! -user "$user" -o ! -group "$group" \) \
    -exec chown -h "$user:$group" {} +
# Everyone may read: nginx serves the files from the same volume
find -P "$dir" ! -type l \( \( -type f ! -perm -644 \) -o \( -type d ! -perm -755 \) \) \
    -exec chmod u+rwX,go+rX {} +
