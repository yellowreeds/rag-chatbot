"""Keep drawing originals and checkpoints separate from the RAG document index."""
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID, uuid4
import hashlib
import shutil

from drawing_common import STEPS, checkpoint, inspect_dwg, read_json, write_json
from storage import write_lock

BASE = Path(__file__).resolve().parent
DATA = BASE / 'data' / 'drawings'


def drawing_folder(identifier):
    return DATA / str(UUID(identifier))


def read_drawing(identifier):
    return read_json(drawing_folder(identifier) / 'drawing.json')


def upload_drawing(name, content):
    name = name.replace('\\', '/').split('/')[-1]
    if Path(name).suffix.lower() != '.dwg' or not 6 <= len(content) <= 100 * 1024 * 1024:
        raise ValueError('Choose a DWG file of at most 100 MB.')
    identifier = str(uuid4())
    folder = drawing_folder(identifier)
    folder.mkdir(parents=True)
    source = folder / 'source.dwg'
    try:
        source.write_bytes(content)
        info = inspect_dwg(source)
        record = {'id': identifier, 'name': name, 'source': str(source), 'sha256': info['sha256']}
        write_json(folder/'drawing.json', record)
        checkpoint(folder, 1, 'completed', {**info, 'original_name': name})
        for step in range(2, 6):
            checkpoint(folder, step, 'pending')
    except Exception:
        shutil.rmtree(folder)
        raise
    return record


def drawings():
    items, errors = [], []
    for path in sorted(DATA.glob('*/drawing.json')):
        try:
            item = read_drawing(path.parent.name)
            if item['id'] != path.parent.name:
                raise ValueError('Drawing identifier does not match its folder.')
            items.append(item)
        except (OSError, ValueError, KeyError) as error:
            errors.append(f'{path.parent.name}: {error}')
    return items, errors


def saved_step(record, step):
    return read_json(drawing_folder(record['id']) / f'step_{step:02}.json')


def run_step(record, step, operation):
    if step not in range(2, 6):
        raise ValueError('Choose a processing step from 02 to 05.')
    folder = drawing_folder(record['id'])
    with write_lock():
        if read_drawing(record['id']) != record:
            raise ValueError('Drawing changed. Refresh before processing.')
        if saved_step(record, step-1)['status'] != 'completed':
            raise ValueError(f'Complete Step {step-1:02} first.')
        if hashlib.sha256(Path(record['source']).read_bytes()).hexdigest() != record['sha256']:
            raise ValueError('The original DWG changed. Upload it as a new drawing.')
        # Keep prior artifacts so a reprocess never erases the earlier evidence.
        attempt = folder / f'step_{step:02}' / uuid4().hex[:12]
        attempt.mkdir(parents=True)
        checkpoint(folder, step, 'running', {'artifact_directory': str(attempt)})
        for later in range(step+1, 6):
            checkpoint(folder, later, 'pending')
        try:
            result = operation(attempt)
        except Exception as error:
            checkpoint(folder, step, 'failed', {'artifact_directory': str(attempt)}, error)
            raise
        checkpoint(folder, step, 'completed', result)
    return result


def processing_options(language='English', dpi=300, treatment='cleaned', converter='auto', oda_exe=None):
    return SimpleNamespace(languages='en' if language == 'English' else 'ko,en', dpi=dpi,
                           ocr_image=treatment, rotations=[90, 270], max_tiles=512,
                           model_dir=BASE/'data'/'ocr_models', no_download=False,
                           converter=converter, oda_exe=oda_exe or None)


def confirm_preview(record):
    with write_lock():
        state = saved_step(record, 3)
        if state['status'] != 'completed':
            raise ValueError('Render the drawing layouts first.')
        checkpoint(drawing_folder(record['id']), 3, 'completed', {**state['data'], 'preview_confirmed': True})
