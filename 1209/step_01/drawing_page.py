"""DWG workspace shell; each overlay adds its own checkpoint panel."""
from pathlib import Path

import streamlit as st

from drawing_common import STEPS
from drawing_store import drawings, read_drawing, upload_drawing


def drawing_page(step):
    import drawing_panels

    st.title('Drawings')
    st.write('Extract text from a DWG, inspect the evidence, and review the transcription.')
    notice = st.session_state.pop('drawing_notice', None)
    if notice:
        st.success(notice)
    with st.expander('Add drawings', expanded=True):
        with st.form('dwg_upload'):
            files = st.file_uploader('Choose DWG files', type=['dwg'], accept_multiple_files=True)
            st.caption('DWG originals only · up to 100 MB each. Generated images and text stay in this workspace.')
            added = st.form_submit_button('Add drawings', type='primary')
        if added:
            successes, errors = [], []
            for file in files or []:
                try:
                    successes.append(upload_drawing(file.name, file.getvalue()))
                except (OSError, ValueError) as error:
                    errors.append(f'{file.name}: {error}')
            if not files:
                errors.append('Choose at least one DWG file.')
            if successes:
                st.session_state.selected_drawing = successes[-1]['id']
                st.session_state.drawing_notice = f'Added {len(successes)} drawing(s). Originals inspected and saved.'
            st.session_state.drawing_upload_errors = errors
            st.rerun()
    for error in st.session_state.pop('drawing_upload_errors', []):
        st.error(error)
    items, errors = drawings()
    for error in errors:
        st.warning(error)
    if not items:
        st.info('Add a DWG to start. Its saved checkpoints will appear here as you progress.')
        return
    options = {item['id']: item for item in items}
    if st.session_state.get('selected_drawing') not in options:
        st.session_state.selected_drawing = next(iter(options))
    identifier = st.selectbox('Drawing', list(options), format_func=lambda value: options[value]['name'],
                              key='selected_drawing')
    record = read_drawing(identifier)
    st.header(record['name'])
    st.caption(f'This checkpoint includes Steps 01–{step:02}. Drawing extraction stays separate from document chat.')
    st.download_button('Download original DWG', Path(record['source']).read_bytes(), file_name=record['name'])
    stages = list(range(1, step + 1))
    if st.session_state.get('drawing_stage') not in stages:
        st.session_state.drawing_stage = 1
    selected = st.radio(
        'Drawing stage', stages, format_func=lambda i: f'{i:02} · {STEPS[i]}',
        horizontal=True, key='drawing_stage',
    )
    getattr(drawing_panels, f'step_{selected:02}')(record)
