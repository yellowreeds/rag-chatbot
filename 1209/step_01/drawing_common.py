"""Shared checkpoint I/O and DWG validation, matching the CLI probe."""
import json
import re
import hashlib
from pathlib import Path
from datetime import datetime, timezone
STEPS = {1: 'Accept and inspect DWG', 2: 'Convert and extract native text',
         3: 'Render layouts for verification', 4: 'Enhance images and apply OCR',
         5: 'Consolidate and export for review'}

def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
    temporary.replace(path)

def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))

def checkpoint(root, step, status, data=None, error=None):
    value = {'step': step, 'name': STEPS[step], 'status': status,
             'updated_at': datetime.now(timezone.utc).isoformat(), 'data': data or {}}
    if error:
        value['error'] = str(error)
    write_json(root / f'step_{step:02}.json', value)
    return value

def inspect_dwg(source):
    if source.suffix.lower() != '.dwg':
        raise ValueError('Input must be a DWG, not a PDF or DXF.')
    size = source.stat().st_size
    if not 6 <= size <= 100 * 1024 * 1024:
        raise ValueError('Use a nonempty DWG no larger than 100 MB.')
    content = source.read_bytes()
    version = content[:6].decode('ascii', errors='replace')
    if not re.fullmatch(r'AC10\d{2}', version):
        raise ValueError('The file does not have a recognized DWG header.')
    return {'source': str(source), 'bytes': size, 'dwg_version': version,
            'sha256': hashlib.sha256(content).hexdigest()}
