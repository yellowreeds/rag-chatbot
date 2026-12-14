"""Versioned workshop artifacts; the previous week's checkpoints stay untouched."""
import hashlib
from pathlib import Path
from uuid import uuid4

from drawing_common import read_json, write_json
from drawing_store import drawing_folder, saved_step
from storage import write_lock


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def source_key(record):
    if digest(record['source']) != record['sha256']:
        raise ValueError('The DWG changed. Upload it again in Drawings.')
    rendered = saved_step(record, 3)
    if rendered['status'] != 'completed' or not rendered['data'].get('preview_confirmed'):
        raise ValueError('In Drawings, convert the DWG, render layouts, and confirm the preview first.')
    return {'dwg': record['sha256'], 'renderings': [digest(item['pdf']) for item in rendered['data']['layouts']]}


def root(record):
    return drawing_folder(record['id'])/'vision_workshop'


def state(record, number):
    path = root(record)/f'step_{number:02}.json'
    if not path.exists():
        return {'status': 'pending'}
    value = read_json(path)
    if value['source_key'] != source_key(record):
        return {'status': 'stale'}
    if number > 1:
        parent = state(record, number-1)
        if parent['status'] != 'completed' or value['parent_revision'] != parent['revision']:
            return {'status': 'stale'}
    return value


def begin(record, number, config=None, resume=False):
    with write_lock():
        parent = state(record, number-1) if number > 1 else None
        if parent and parent['status'] != 'completed':
            raise ValueError(f'Finish this week’s Step {number-1:02} first.')
        previous = state(record, number)
        if resume and previous['status'] in {'partial', 'failed', 'running', 'completed'} and previous.get('config') == config:
            return previous
        revision = uuid4().hex
        folder = root(record)/f'step_{number:02}'/revision
        folder.mkdir(parents=True)
        value = {'step': number, 'revision': revision, 'parent_revision': parent['revision'] if parent else None,
                 'source_key': source_key(record), 'status': 'running', 'folder': str(folder), 'config': config}
        write_json(root(record)/f'step_{number:02}.json', value)
        return value


def finish(record, value, data, status='completed'):
    with write_lock():
        current = state(record, value['step'])
        if current.get('revision') != value['revision']:
            raise ValueError('Inputs or checkpoints changed during processing. Start this step again.')
        updated = {**value, 'status': status, 'data': data}
        write_json(root(record)/f'step_{value["step"]:02}.json', updated)
    return updated


def execute(record, number, operation):
    value = begin(record, number)
    try:
        data = operation(Path(value['folder']))
    except Exception as error:
        finish(record, value, {'error': str(error)}, 'failed')
        raise
    return finish(record, value, data)
