"""Publish exactly one extraction variant per drawing to the existing RAG library."""
import base64
from pathlib import Path
from uuid import UUID, uuid5

import storage
from chunking import chunk_document
from drawing_common import read_json
from drawing_store import drawing_folder
from vision_store import state


def document_from_extraction(record, method):
    if method not in {'EasyOCR', 'Qwen'}:
        raise ValueError('Choose EasyOCR or Qwen.')
    comparison = state(record, 4)
    if comparison['status'] != 'completed':
        raise ValueError('Build the current comparison first.')
    data = read_json(comparison['data']['json'])
    baseline = state(record, 1)['data']
    # Use last week's consolidated OCR selections, not every competing raw pass.
    ocr = read_json(baseline['export']['json_file'])['records']
    pages = []
    for tile in data['tiles']:
        if method == 'EasyOCR':
            readings = [r['text'] for r in ocr if r.get('method') == 'ocr' and r.get('tile') == tile['tile']]
        else:
            readings = [(' [MODEL UNCERTAIN] ' if r['uncertain'] else '') + r['text']
                        for r in tile['vision_result']['transcription']['readings']]
        if not readings:
            continue
        source = Path(tile['source_image']).resolve()
        if not source.is_relative_to(drawing_folder(record['id']).resolve()) or not source.is_file():
            raise ValueError('The drawing source tile is missing or outside this drawing folder.')
        pages.append({'page': None, 'sheet': f"{tile['layout']} · tile {tile['tile']} · {method}",
                      'text': '\n'.join(readings), 'method': method, 'drawing_id': record['id'],
                      'tile': tile['tile'], 'tile_image': str(source), 'review_status': 'UNREVIEWED'})
    if not pages:
        raise ValueError('This extraction has no readable text to index.')
    text = '\n\n'.join(f"[{page['sheet']}]\n{page['text']}" for page in pages)
    identifier = str(uuid5(UUID(record['id']), 'vision-workshop-transcription'))
    document = {'id': identifier, 'name': f"{record['name']} · {method} (unreviewed)",
                'original_name': Path(record['name']).stem + '-transcription.txt',
                'content': base64.b64encode(text.encode()).decode(), 'text': text, 'pages': pages,
                'chunk_size': 150, 'overlap': 30, 'extraction_method': method,
                'drawing_origin': {'drawing_id': record['id'], 'comparison_revision': comparison['revision']}}
    document['chunks'] = chunk_document(document, 150, 30)
    return document


def activate(record, method):
    document = document_from_extraction(record, method)
    previous = storage.read_document(document['id']) if storage.record_path(document['id']).exists() else None
    storage.write_document(document, previous)
    return {'document_id': document['id'], 'method': method, 'name': document['name']}


def check_active(record):
    saved = state(record, 5)
    if saved['status'] != 'completed':
        raise ValueError('Activate an extraction method first.')
    current = storage.read_document(saved['data']['document_id'])
    expected = document_from_extraction(record, saved['data']['method'])
    if current != expected:
        raise ValueError('The active transcription changed. Activate the selected extraction again.')
    return current
