"""User-facing DWG upload and Qwen extraction, without classroom diagnostics."""
from pathlib import Path
import streamlit as st
from drawing_common import read_json
from drawing_store import drawings, read_drawing, drawing_folder, upload_drawing
from drawing_vision import process_drawing
from diagnostics import log_error


def drawing_page(step=1):
    st.title('Drawings')
    st.write('Add a DWG and read its visible text with Qwen. Keep the source image beside the extracted labels.')
    notice = st.session_state.pop('drawing_notice',None)
    if notice:
        st.success(notice)
    with st.form('dwg_upload'):
        files=st.file_uploader('Choose DWG files',type=['dwg'],accept_multiple_files=True)
        st.caption('Up to 100 MB per drawing. DWG conversion requires LibreDWG or ODA on this computer.')
        submitted=st.form_submit_button('Add drawings')
    if submitted:
        successes=[]
        for file in files or []:
            try:
                successes.append(upload_drawing(file.name,file.getvalue()))
            except Exception as error:
                log_error('drawing_upload',error,name=file.name)
                st.error(f'{file.name} could not be added. Check that it is a valid DWG within the size limit.')
        if successes:
            st.session_state.selected_drawing=successes[-1]['id']
            st.session_state.drawing_notice=f'Added {len(successes)} drawing(s).'
            st.rerun()
        elif not files:
            st.info('Choose a DWG file first.')
    items,errors=drawings()
    for error in errors:
        log_error('drawing_library',ValueError(error))
        st.warning('A saved drawing could not be opened. Add its original DWG again.')
    if not items:
        st.info('Your drawings will appear here after upload.')
        return
    options={item['id']:item for item in items}
    if st.session_state.get('selected_drawing') not in options:
        st.session_state.selected_drawing=next(iter(options))
    identifier=st.selectbox('Drawing',list(options),key='selected_drawing',format_func=lambda key:options[key]['name'])
    record=read_drawing(identifier)
    st.header(record['name'])
    if st.button('Read drawing text',type='primary'):
        try:
            with st.spinner('Converting the drawing and reading its text. This can take several minutes…',show_time=True):
                process_drawing(record)
        except Exception as error:
            log_error('drawing_extraction',error,drawing_id=identifier)
            st.error('The drawing could not be read completely. Check your CAD converter and Ollama, then try again.')
    path=drawing_folder(identifier)/'vision_result.json'
    status_path=drawing_folder(identifier)/'vision_status.json'
    current=read_json(status_path).get('status') if status_path.exists() else None
    if current in {'processing','failed'}:
        st.info('Reading is unfinished. Retry to reuse completed image requests. The previous successful result, if any, remains below.')
    if not path.exists():
        return
    result=read_json(path)
    if result['status']!='completed':
        st.info('Reading is unfinished. Choose Read drawing text to retry; completed image requests can be reused.')
        return
    st.caption('Automatic transcription. Check important symbols and dimensions against the source image.')
    for page in result['pages']:
        with st.expander(page['layout'],expanded=True):
            st.image(page['preview'],caption='Rendered drawing',width='stretch')
            st.text(page['text'] or 'No readable text found in this layout.')
    st.download_button('Download extracted text',result['text'],Path(record['name']).stem+'-text.txt')
