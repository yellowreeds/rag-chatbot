"""The tested side-by-side report, reused for workshop artifacts."""
import html
import os
from pathlib import Path
from drawing_common import read_json, write_json
from vision_tiles import match_baseline as matched_tiles

def comparison_report(folder, crops, ocr, results, seconds):
    tiles = matched_tiles(crops, ocr)
    by_id = {row['id']: row for row in results}
    completed = sum(row['status'] == 'completed' for row in results)
    status = ('failed' if any(row['status'] == 'failed' for row in results) else
              'completed_unreviewed' if completed == len(crops) else 'partial')
    rows, sections = [], []
    esc = lambda value: html.escape(str(value), quote=True)
    for crop in crops:
        tile = tiles[crop['tile_number']]
        result = by_id.get(crop['id'], {'status': 'pending'})
        rows.append({'tile': crop['tile_number'], 'layout': crop['layout'],
                     'source_image': crop['tile_image'], 'bbox': crop['tile_bbox'],
                     'easyocr_records': tile['records'], 'vision_result': result})
        ocr_text = '\n'.join(f"{r['text']}  [confidence {r['confidence']:.3f}; "
                             f"rotation {r.get('rotation_degrees', 0)}°]" for r in tile['records'])
        readings = result.get('transcription', {}).get('readings', [])
        qwen_text = ('\n'.join(('? ' if r['uncertain'] else '') + r['text'] for r in readings)
                     if result['status'] == 'completed' else result.get('error', 'Pending'))
        image = esc(Path(os.path.relpath(crop['tile_image'], folder)).as_posix())
        sections.append(f'<section><h2>Tile {crop["tile_number"]} · {esc(crop["layout"])}</h2>'
                        f'<a href="{image}"><img src="{image}" loading="lazy"></a><div class="columns">'
                        f'<article><h3>EasyOCR · last week</h3><pre>{esc(ocr_text or "No text reported")}</pre></article>'
                        f'<article><h3>Qwen · {esc(result["status"])}</h3>'
                        f'<pre>{esc(qwen_text or "No text reported")}</pre></article></div></section>')
    data = {'status': status, 'review_status': 'UNREVIEWED', 'total_tiles': len(crops),
            'vision_completed': completed,
            'easyocr_stage_seconds': seconds,
            'vision_recorded_request_seconds': round(sum(r.get('seconds', 0) for r in results), 3),
            'timing_note': 'EasyOCR includes loading, preprocessing and selective rotations; Qwen time is requests only. '
                           'Cached requests retain their original duration. Shared conversion/rendering excluded.',
            'comparison_note': 'Identical original tile pixels and geometry; EasyOCR uses last week\'s cleaned images '
                               'and selective rotations. Qwen reads original broad tiles without OCR text. '
                               'Counts and model confidence do not measure accuracy. Overlap duplicates remain.',
            'tiles': rows}
    write_json(folder/'comparison.json', data)
    write_json(folder/'vision'/'results.json', {'status': status, 'results': results})
    transcript = []
    for row in results:
        transcript.append(f"[{row['layout']} / tile {row['tile_number']} / {row['status']}]")
        transcript.extend(('? ' if reading['uncertain'] else '') + reading['text']
                          for reading in row.get('transcription', {}).get('readings', []))
        if row.get('error'):
            transcript.append(row['error'])
    (folder/'vision'/'extracted_text.txt').write_text('\n'.join(transcript), encoding='utf-8')
    page = ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" '
            'content="width=device-width, initial-scale=1"><title>EasyOCR vs Qwen</title><style>'
            'body{font:17px system-ui;max-width:1250px;margin:40px auto;padding:0 24px;color:#172132}'
            'section{border-top:1px solid #cbd5e1;margin-top:32px;padding-top:16px}img{max-width:100%;max-height:700px}'
            '.columns{display:grid;grid-template-columns:1fr 1fr;gap:24px}article{background:#f1f5fa;padding:18px;min-width:0}'
            'pre{white-space:pre-wrap;overflow-wrap:anywhere;font:16px system-ui}p{line-height:1.6}'
            '@media(max-width:700px){.columns{grid-template-columns:1fr}}</style>'
            f'<h1>EasyOCR versus Qwen vision</h1><p>{esc(status)} · {completed}/{len(crops)} Qwen tiles completed.</p>'
            f'<p>{esc(data["comparison_note"])}</p><p>EasyOCR stage: {seconds:.1f}s. '
            f'Qwen recorded requests: {data["vision_recorded_request_seconds"]:.1f}s. {esc(data["timing_note"])}</p>'
            '<p>Check each image yourself. ? means Qwen reported uncertainty; unflagged text can still be wrong. '
            'EasyOCR confidence and Qwen uncertainty are not comparable scores. '
            'Native CAD text is saved separately in shared/converted/native_text.json.</p>'
            + ''.join(sections) + '</html>')
    (folder/'comparison.html').write_text(page, encoding='utf-8')
    return status

