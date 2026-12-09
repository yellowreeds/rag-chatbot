"""Save explicit human corrections without replacing the raw OCR evidence."""
from drawing_common import read_json, write_json
from drawing_store import saved_step
from storage import write_lock


def start_review(export, folder):
    raw = read_json(export['json_file'])
    review = {'status': 'UNREVIEWED', 'ocr_unsupported_symbols': raw.get('ocr_unsupported_symbols', []),
              'records': [{'source': r, 'text': r['text'], 'reviewed': False, 'excluded': False}
                          for r in raw['records']]}
    path = folder / 'review.json'
    write_json(path, review)
    return {**export, 'review_file': str(path)}


def load_review(record):
    state = saved_step(record, 5)
    if state['status'] != 'completed':
        raise ValueError('Consolidate the current OCR results before reviewing them.')
    return read_json(state['data']['review_file'])


def save_review(record, previous, index, text, excluded):
    if not isinstance(text, str) or (not text.strip() and not excluded):
        raise ValueError('Enter a transcription or exclude this false detection.')
    if not 0 <= index < len(previous['records']):
        raise ValueError('The selected text region is no longer available.')
    state = saved_step(record, 5)
    if state['status'] != 'completed':
        raise ValueError('The drawing was reprocessed. Consolidate it again before reviewing.')
    path = state['data']['review_file']
    with write_lock():
        if saved_step(record, 5) != state:
            raise ValueError('The extraction changed. Refresh before saving the review.')
        current = read_json(path)
        if current != previous:
            raise ValueError('The review changed in another tab. Refresh before saving.')
        current['records'][index].update(text=text.strip(), reviewed=True, excluded=bool(excluded))
        rows = current['records']
        current['status'] = 'REVIEWED_BY_USER' if rows and all(r['reviewed'] for r in rows) else 'PARTIALLY_REVIEWED'
        write_json(path, current)
    return current


def review_text(review):
    return '\n'.join(r['text'] for r in review['records'] if not r['excluded'])
