"""Checkpoint panels accumulated by copying each workshop overlay."""
import json
from pathlib import Path

import streamlit as st

from drawing_store import drawing_folder, run_step, saved_step


def step_01(record):
    st.subheader('Original file inspected')
    data = saved_step(record, 1)['data']
    a, b = st.columns(2)
    a.metric('DWG header', data['dwg_version'])
    b.metric('File size', f"{data['bytes'] / 1024:.1f} KB")
    st.caption('The file header identifies the DWG format. It does not establish text readability.')
    with st.expander('Inspection checkpoint'):
        st.json(data)


def stage_status(record, number):
    state = saved_step(record, number)
    st.caption('Saved status: ' + state['status'])
    if state.get('error'):
        st.error(state['error'])
    with st.expander('Saved checkpoint JSON'):
        st.json(state)
    st.download_button('Download checkpoint JSON', json.dumps(state, ensure_ascii=False, indent=2),
                       file_name=f"{record['name']}_step_{number:02}.json", key=f'checkpoint_{number}')
    return state


def execute_step(record, number, label, operation, disabled=False):
    ready = saved_step(record, number-1)['status'] == 'completed'
    if not ready:
        st.info(f'Complete Step {number-1:02} first.')
    if saved_step(record, number)['status'] == 'completed':
        st.caption('Running again creates a new artifact set and resets later checkpoints. Earlier artifacts are kept.')
    if st.button(label, type='primary', key=f'execute_{number}', disabled=disabled or not ready):
        try:
            with st.spinner('Processing the drawing…', show_time=True):
                run_step(record, number, operation)
        except Exception as error:
            st.error(f'Processing could not finish: {error}')
        else:
            st.session_state.drawing_notice = f'Step {number:02} completed. Inspect its saved results below.'
            st.rerun()


def step_02(record):
    from drawing_conversion import convert_dwg, load_dxf, native_text
    from drawing_store import processing_options

    st.subheader('Convert and read CAD text')
    st.write('Convert the DWG to DXF and inspect placed text and block attributes.')
    with st.expander('Converter options'):
        converter = st.selectbox('Converter', ['auto', 'libredwg', 'oda'])
        oda = st.text_input('ODA executable path (optional)')
    def convert(folder):
        options = processing_options(converter=converter, oda_exe=oda)
        dxf, tool = convert_dwg(Path(record['source']), folder, options)
        from drawing_common import write_json
        write_json(folder/'conversion.json', {'dxf': str(dxf), 'converter': tool})
        document, fixes = load_dxf(dxf)
        result = {**native_text(document), 'dxf': str(dxf), 'converter': tool, 'audit_fixes': fixes}
        write_json(folder/'native_text.json', result)
        return result
    execute_step(record, 2, 'Convert and extract native text', convert)
    state = stage_status(record, 2)
    if state['status'] == 'completed':
        data = state['data']
        a, b = st.columns(2)
        a.metric('Native text records', len(data['records']))
        b.metric('Layouts found', len(data['layouts']))
        st.dataframe([{'Layout': x['name'], 'Entities': x['entities'], 'Types': str(x['types'])}
                      for x in data['layouts']], hide_index=True, width='stretch')
        if not data['records']:
            st.info('No native text found. Visible lettering may be stored as drawing geometry; OCR is the next route.')
        else:
            st.dataframe(data['records'], hide_index=True, width='stretch')
        st.download_button('Download converted DXF', Path(data['dxf']).read_bytes(), file_name='drawing.dxf')


def step_03(record):
    from drawing_conversion import load_dxf
    from drawing_render import render_layouts
    from drawing_store import confirm_preview

    st.subheader('Verify the drawing preview')
    st.write('Check that the rendered drawing matches the CAD viewer before evaluating OCR.')
    def render(folder):
        document, _ = load_dxf(saved_step(record, 2)['data']['dxf'])
        return render_layouts(document, folder)
    execute_step(record, 3, 'Render layouts', render)
    state = stage_status(record, 3)
    if state['status'] == 'completed':
        layouts = state['data']['layouts']
        index = st.selectbox('Rendered layout', range(len(layouts)), format_func=lambda i: layouts[i]['layout'])
        item = layouts[index]
        st.image(item['preview'], caption=item['layout'], width='stretch')
        st.download_button('Download layout preview', Path(item['preview']).read_bytes(), file_name='drawing-preview.png')
        if state['data'].get('preview_confirmed'):
            st.success('Preview comparison confirmed by you. OCR is available in Step 04.')
        else:
            checked = st.checkbox('I compared all rendered layouts with the CAD viewer.')
            if st.button('Confirm preview comparison', disabled=not checked):
                try:
                    confirm_preview(record)
                except Exception as error:
                    st.error(str(error))
                else:
                    st.rerun()


def step_04(record):
    from drawing_ocr import run_ocr
    from drawing_store import processing_options
    from drawing_common import read_json

    st.subheader('Read the drawing text')
    st.write('Enhance image tiles, read horizontal text, and rotate likely vertical regions.')
    language = st.selectbox('Recognition language', ['English', 'Korean + English'])
    with st.expander('OCR options'):
        dpi = st.selectbox('Render resolution (DPI)', [200, 300, 400], index=1)
        treatment = st.selectbox('OCR image treatment', ['cleaned', 'thickened', 'darkened', 'original'])
    previous = saved_step(record, 3)
    verified = previous['status'] == 'completed' and previous['data'].get('preview_confirmed', False)
    if not verified:
        st.info('Confirm the preview comparison in Step 03 before running OCR.')
    def recognize(folder):
        options = processing_options(language, dpi, treatment)
        result = run_ocr(previous['data'], folder, options)
        result['settings'] = {'language': language, 'dpi': dpi, 'image_treatment': treatment}
        return result
    execute_step(record, 4, 'Process OCR', recognize, disabled=not verified)
    state = stage_status(record, 4)
    if state['status'] != 'completed':
        return
    data = state['data']
    a, b, c = st.columns(3)
    a.metric('Image tiles', len(data['tiles']))
    b.metric('Raw detections', len(data['records']))
    c.metric('Low-confidence detections', data['low_confidence_count'])
    unsupported = [c for c, supported in data.get('recognizer_character_support', {}).items() if supported is False]
    if unsupported:
        st.warning('This recognizer cannot emit these symbols: ' + ' '.join(unsupported) + '. Keep them in mind during review.')
    st.caption('Confidence is a model score, not proof that a value is correct.')
    if data['records']:
        st.dataframe([{'Text': x['text'], 'Confidence': round(x['confidence'], 3), 'Tile': x['tile'],
                       'Rotation': x['rotation_degrees']} for x in data['records']], hide_index=True, width='stretch')
    index = st.selectbox('Inspect image tile', range(len(data['tiles'])), format_func=lambda i: f'Tile {i+1}')
    tile = read_json(data['tiles'][index])
    left, right = st.columns(2)
    left.image(tile['images']['original'], caption='Original tile', width='stretch')
    right.image(tile['images'][data['preprocessing']], caption='OCR input', width='stretch')
    with st.expander('Removed drawing lines'):
        st.image(tile['images']['line_mask'], caption='White pixels mark strokes selected for removal.', width='stretch')
    rotated = [p for p in tile['passes'] if p['rotation_degrees']]
    if rotated:
        choice = st.selectbox('Inspect a rotated crop', range(len(rotated)),
                              format_func=lambda i: f"Crop {i+1}: {rotated[i]['rotation_degrees']} degrees")
        st.image(rotated[choice]['image'], caption='Actual rotated OCR input')


def step_05(record):
    from drawing_export import export_text
    from drawing_review import load_review, review_text, save_review, start_review
    from drawing_common import read_json
    from PIL import Image

    st.subheader('Review and export')
    st.write('Compare each primary reading with its source. Correct mistakes or exclude false detections.')
    def combine(folder):
        export = export_text(saved_step(record, 2)['data'], saved_step(record, 4)['data'], folder)
        return start_review(export, folder)
    execute_step(record, 5, 'Consolidate OCR readings', combine)
    state = stage_status(record, 5)
    if state['status'] != 'completed':
        return
    data = state['data']
    a, b, c = st.columns(3)
    a.metric('Primary readings', data['retained_records'])
    b.metric('With alternatives', data['regions_with_alternatives'])
    c.metric('Flagged by heuristics', data['flagged_records'])
    st.caption('An unflagged reading can still be incorrect. Engineering symbols may be absent from the recognizer alphabet.')
    review = load_review(record)
    rows = review['records']
    if not rows:
        st.warning('No text was recovered. Inspect the drawing images and OCR settings before exporting.')
        return
    reviewed = sum(r['reviewed'] for r in rows)
    st.progress(reviewed / len(rows), text=f'{reviewed} of {len(rows)} regions reviewed by you')
    token = Path(data['review_file']).parent.name
    index = st.selectbox('Text region', range(len(rows)), key=f'review_region_{record["id"]}_{token}',
                         format_func=lambda i: f"{i+1}. {'Reviewed' if rows[i]['reviewed'] else 'Pending'} · {rows[i]['text'][:60]}")
    row, source = rows[index], rows[index]['source']
    image_column, text_column = st.columns(2)
    with image_column:
        if source.get('tile_image'):
            try:
                tile = read_json(Path(source['tile_image']).parent / 'result.json')
                left, top, _, _ = tile['bbox']
                x0, y0, x1, y1 = source['bbox']
                with Image.open(source['tile_image']) as image:
                    crop = image.crop((max(0, int(x0-left)-16), max(0, int(y0-top)-16),
                                       min(image.width, int(x1-left)+16), min(image.height, int(y1-top)+16)))
                    st.image(crop, caption='Original source region', width='stretch')
            except (OSError, ValueError, KeyError) as error:
                st.warning(f'The source crop could not be shown: {error}')
        else:
            st.info('This entry comes from native CAD text. Inspect the Step 03 preview to verify it.')
    with text_column:
        st.write('Primary extraction: ' + source['text'])
        if source.get('alternative_texts'):
            st.write('Alternative readings: ' + ', '.join(source['alternative_texts']))
        if 'confidence' in source:
            st.caption(f"Confidence {source['confidence']:.3f} · {source.get('selection_reason', 'native text')}")
        with st.form(f'edit_review_{record["id"]}_{token}_{index}'):
            text = st.text_area('Reviewed transcription', value=row['text'], max_chars=4000,
                                help='Preserve printed symbols, decimal points and units. Do not infer missing values.')
            excluded = st.checkbox('Exclude this false detection', value=row['excluded'])
            confirmed = st.checkbox('I checked this entry against the drawing.')
            submitted = st.form_submit_button('Save reviewed entry')
        if submitted:
            try:
                if not confirmed:
                    raise ValueError('Check the entry against the drawing before marking it reviewed.')
                save_review(record, review, index, text, excluded)
            except (OSError, ValueError) as error:
                st.error(str(error))
            else:
                st.rerun()
    with st.expander('All original OCR candidates for this region'):
        st.json(source.get('candidates', [source]))
    st.caption('Review status: ' + review['status'] + '. Reviewed means checked by you; the application does not certify dimensions.')
    left, right = st.columns(2)
    left.download_button('Download transcription TXT', review_text(review),
                          file_name=Path(record['name']).stem+'-transcription.txt', mime='text/plain')
    right.download_button('Download review JSON', json.dumps(review, ensure_ascii=False, indent=2),
                           file_name=Path(record['name']).stem+'-review.json', mime='application/json')
    with st.expander('Raw extraction exports'):
        st.download_button('Download raw extraction TXT', Path(data['text_file']).read_bytes(), file_name='extracted_text.txt')
        st.download_button('Download raw extraction JSON', Path(data['json_file']).read_bytes(), file_name='extracted_text.json')
