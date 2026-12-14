"""Inspect improvements and remaining errors without assuming vision is correct."""
from pathlib import Path
import streamlit as st
from drawing_common import read_json
from vision_compare import comparison_report
from vision_store import execute, state


def compare(record, folder):
    baseline, tiles, qwen = (state(record, n)['data'] for n in (1,2,3))
    (folder/'vision').mkdir()
    status = comparison_report(folder, tiles['crops'], baseline['ocr'], qwen['results'], baseline['seconds'])
    if status != 'completed_unreviewed':
        raise ValueError('The comparison needs a completed vision result for every tile.')
    return {'json': str(folder/'comparison.json'), 'html': str(folder/'comparison.html')}


def render(record):
    st.header('04 · Compare OCR and vision')
    st.write('Compare both methods against the original pixels. Look for improved symbols, missing characters, '
             'incorrect numbers and overlap duplicates. Neither method is the reference answer.')
    if st.button('Build comparison report', type='primary'):
        execute(record, 4, lambda folder: compare(record, folder))
    saved = state(record, 4)
    if saved['status'] != 'completed':
        return
    data = read_json(saved['data']['json'])
    a,b = st.columns(2)
    a.metric('EasyOCR stage seconds', data['easyocr_stage_seconds'])
    b.metric('Qwen request seconds', data['vision_recorded_request_seconds'])
    st.caption(data['timing_note'])
    st.warning('Model uncertainty is not a correctness check. A confidently reported digit can still be wrong.')
    index = st.selectbox('Compare tile', range(len(data['tiles'])), format_func=lambda i: f'Tile {i+1}')
    tile = data['tiles'][index]
    st.image(tile['source_image'], caption=f"{tile['layout']} · original tile {tile['tile']}", width='stretch')
    left,right = st.columns(2)
    with left:
        st.subheader('EasyOCR baseline')
        st.dataframe([{'Text': row['text'], 'Confidence': row['confidence'],
                       'Rotation': row['rotation_degrees']} for row in tile['easyocr_records']], hide_index=True)
    with right:
        st.subheader('Qwen vision')
        readings = tile['vision_result']['transcription']['readings']
        st.dataframe(readings, hide_index=True)
        if not readings:
            st.caption('No text reported.')
    st.caption('Standalone HTML report: ' + saved['data']['html'])
    st.download_button('Download comparison JSON', Path(saved['data']['json']).read_bytes(), 'ocr-vision-comparison.json')
    st.info('For the sample drawing, inspect tiles 8 and 15–17 for symbols and angled labels, '
            'then verify tile 11 carefully. Actual readings may vary between runs.')
