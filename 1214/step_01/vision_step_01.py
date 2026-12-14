"""Run exactly the baseline EasyOCR method, with a separate saved result."""
from pathlib import Path
from time import perf_counter
import streamlit as st
from drawing_common import read_json, write_json
from drawing_store import saved_step, processing_options
from drawing_ocr import run_ocr
from drawing_export import export_text
from vision_store import execute, state


def capture(record, folder):
    started = perf_counter()
    options = processing_options('English', 300, 'cleaned')
    ocr = run_ocr(saved_step(record, 3)['data'], folder, options)
    seconds = round(perf_counter()-started, 3)
    write_json(folder/'ocr.json', ocr)
    exports = folder/'export'
    exports.mkdir()
    summary = export_text(saved_step(record, 2)['data'], ocr, exports)
    return {'ocr': ocr, 'seconds': seconds, 'export': summary,
            'settings': {'languages': 'en', 'dpi': 300, 'image': 'cleaned', 'rotations': [90,270]}}


def render(record):
    st.header('01 · Preserve the OCR baseline')
    st.write('Run last week’s unchanged EasyOCR engine: English, 300 DPI, cleaned images, and selective vertical rotations. '
             'This creates a separate baseline without replacing the Drawings checkpoints.')
    st.caption('Before running: Drawings → convert → render → compare all previews with your CAD viewer → confirm.')
    st.warning('Running this step again invalidates the later workshop steps. Earlier artifacts are retained.')
    if st.button('Run and save OCR baseline', type='primary'):
        with st.spinner('Reading the drawing with EasyOCR…', show_time=True):
            execute(record, 1, lambda folder: capture(record, folder))
    saved = state(record, 1)
    if saved['status'] != 'completed':
        st.info('No current baseline saved yet.')
        return
    data = saved['data']
    a,b,c = st.columns(3)
    a.metric('Tiles', len(data['ocr']['tiles']))
    b.metric('Raw readings', len(data['ocr']['records']))
    c.metric('OCR stage seconds', data['seconds'])
    st.caption('Readings and confidence scores do not measure accuracy. Inspect symbols, numbers and stray detections.')
    tile_index = st.selectbox('Inspect baseline tile', range(len(data['ocr']['tiles'])), format_func=lambda i: f'Tile {i+1}')
    tile = read_json(data['ocr']['tiles'][tile_index])
    left,right = st.columns(2)
    left.image(tile['images']['original'], caption='Original tile', width='stretch')
    right.image(tile['images']['cleaned'], caption='EasyOCR input', width='stretch')
    st.dataframe([{'Text': r['text'], 'Confidence': r['confidence'], 'Rotation': r['rotation_degrees']}
                  for r in tile['records']], hide_index=True)
    unsupported = data['export']['ocr_unsupported_symbols']
    if unsupported:
        st.warning('This recognizer cannot emit these symbols: ' + ' '.join(unsupported))
    st.download_button('Download baseline text', Path(data['export']['text_file']).read_bytes(), 'ocr-baseline.txt')
