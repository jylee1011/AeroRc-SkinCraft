"""Validate an AeroRc-SkinCraft delivery without extracting it or running Fusion."""
import argparse
import hashlib
import json
import sys
import zipfile

def verify(path):
    members={'layout.f3d','view.png','plan.png','front.png','side.png'}
    with zipfile.ZipFile(path) as z:
        names=z.namelist()
        if len(names)!=6 or set(names)!=members|{'delivery.json'}:
            raise ValueError('missing, duplicate or unexpected ZIP member')
        if z.getinfo('delivery.json').file_size>65536:
            raise ValueError('oversized delivery manifest')
        doc=json.loads(z.read('delivery.json'))
        if not isinstance(doc,dict) or doc.get('stage') not in ('preview','closed'):
            raise ValueError('invalid stage')
        if not isinstance(doc.get('files'),dict) or set(doc['files'])!=members:
            raise ValueError('invalid file list')
        for key in ('run','release'):
            if not isinstance(doc.get(key),str) or not doc[key].strip():
                raise ValueError('missing '+key)
        for name in sorted(members):
            with z.open(name) as f:
                if not z.getinfo(name).file_size or hashlib.file_digest(f,'sha256').hexdigest()!=doc['files'][name]:
                    raise ValueError('empty or changed file: '+name)
        return doc

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('zip')
    try:
        doc=verify(parser.parse_args().zip)
    except (OSError,ValueError,RuntimeError,zipfile.BadZipFile) as exc:
        sys.exit(f'Invalid delivery: {exc}')
    print('5 hashes OK',doc['stage'],doc['release'],doc['run'])
