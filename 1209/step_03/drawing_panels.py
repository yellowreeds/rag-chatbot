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
