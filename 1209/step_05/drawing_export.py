"""Drawing workshop functions shared in behavior with the CLI probe."""
from drawing_common import write_json
from drawing_ocr import overlap

def merge_records(native, ocr):
    kept, removed, groups = [], [], []
    for record in native:
        if any(record['layout'] == previous['layout'] and record.get('entity_path') == previous.get('entity_path')
               and record['text'] == previous['text'] for previous in kept):
            removed.append(record)
        else:
            kept.append(dict(record))
    for record in ocr:
        box = record['bbox']
        area = max(1, (box[2]-box[0])*(box[3]-box[1]))
        for group in groups:
            anchor = group[0]
            other = anchor['bbox']
            other_area = max(1, (other[2]-other[0])*(other[3]-other[1]))
            # Similar box sizes prevent a small fragment from absorbing a neighboring full label.
            if (record['layout'] == anchor['layout'] and overlap(box, other) >= .6
                    and min(area, other_area) / max(area, other_area) >= .45):
                group.append(record)
                break
        else:
            groups.append([record])
    for group in groups:
        box = group[0]['bbox']
        vertical = box[3]-box[1] > 1.3*(box[2]-box[0])
        def priority(record):
            rotated = record.get('rotation_degrees', 0) != 0
            return (rotated == vertical, record.get('confidence', 0))
        primary = max(group, key=priority)
        record = dict(primary)
        record['candidates'] = group
        record['selection_reason'] = ('rotated vertical region' if primary.get('rotation_degrees', 0)
                                      else 'normal reading')
        record['alternative_texts'] = sorted({r['text'] for r in group
                                              if r['text'].casefold() != primary['text'].casefold()})
        record['requires_review'] = bool(record['alternative_texts']) or record.get('confidence', 0) < .6
        removed.extend(r for r in group if r is not primary and r['text'].casefold() == primary['text'].casefold())
        kept.append(record)
    kept.sort(key=lambda r: (r['layout'], r['method'], round(r.get('bbox', [0, 0])[1]/12),
                             r.get('bbox', [0])[0]))
    return kept, removed

def export_text(native, ocr, folder):
    records, removed = merge_records(native['records'], ocr['records'])
    unsupported = [symbol for symbol, supported in ocr.get('recognizer_character_support', {}).items()
                   if supported is False]
    write_json(folder/'extracted_text.json', {'review_status': 'UNREVIEWED', 'records': records,
                                             'ocr_unsupported_symbols': unsupported,
                                             'removed_overlap_detections': removed})
    text = []
    for record in records:
        flag = ' [CHECK: competing reading or low confidence]' if record.get('requires_review') else ''
        text.append(f"[{record['layout']} / {record['method']}] {record['text']}{flag}")
    (folder/'extracted_text.txt').write_text('\n'.join(text), encoding='utf-8')
    return {'text_file': str(folder/'extracted_text.txt'), 'json_file': str(folder/'extracted_text.json'),
            'native_records': len(native['records']), 'ocr_records_before_merge': len(ocr['records']),
            'retained_records': len(records), 'removed_overlap_detections': len(removed),
            'regions_with_alternatives': sum(bool(r.get('alternative_texts')) for r in records),
            'ocr_unsupported_symbols': unsupported,
            'flagged_records': sum(bool(r.get('requires_review')) for r in records),
            'review_status': 'UNREVIEWED',
            'warnings': ['Native and OCR text may repeat because their coordinate systems differ.',
                         'This is a text inventory, not a reconstructed engineering table.',
                         'Completion does not guarantee recovery of every character. Verify drawing previews and OCR tiles.']}
