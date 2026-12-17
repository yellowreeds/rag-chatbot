"""One file library for documents, images and DWGs, with automatic search updates."""
import base64
from pathlib import Path
import streamlit as st
import storage
from document_processing import (prepare_document,process_library,refresh_search,
                                 delete_from_library,import_saved_drawings,DRAWINGS)
from diagnostics import log_error,log_event
from text_quality import CHUNK_VERSION
from workspace import document_status,library_state,page_link


def change(action,message):
    try:
        action()
    except Exception as error:
        log_error('library_change',error)
        st.error('The change could not be saved. Check the file or name and try again.')
    else:
        st.session_state.document_notice=message
        st.rerun()


def document_page(step=2):
    st.title('Documents')
    st.write('Upload documents, images or drawings. Process them once, then ask questions in Chat.')
    notice=st.session_state.pop('document_notice',None)
    if notice:
        st.success(notice)
    generation=st.session_state.get('upload_generation',0)
    with st.expander('Add files',expanded=not bool(list(storage.DATA.glob('*.json')))):
        with st.form(f'upload_{generation}'):
            files=st.file_uploader('Choose files',accept_multiple_files=True,
                type=['txt','pdf','docx','hwp','hwpx','xlsx','png','jpg','jpeg','dwg'])
            st.caption('DWG: up to 100 MB. Other files: up to 10 MB each.')
            submitted=st.form_submit_button('Upload files',type='primary')
        if submitted:
            successes,failures=[],[]
            for file in files or []:
                try:
                    successes.append(storage.upload_document(file.name,file.getvalue()))
                except Exception as error:
                    log_error('file_upload',error,name=file.name)
                    failures.append(f'{file.name}: could not be added. Check its format and size.')
            if not files:
                failures.append('Choose at least one file.')
            st.session_state.upload_failures=failures
            if successes:
                st.session_state.selected_document=successes[-1]['id']
                st.session_state.upload_generation=generation+1
                st.session_state.document_notice=f'Added {len(successes)} files. Choose Process to make them available in Chat.'
            st.rerun()
    if next(DRAWINGS.glob('*/drawing.json'),None):
        with st.expander('Bring drawings from the previous version'):
            st.caption('Add saved DWGs to this library. Successful Qwen extractions are reused when the original matches.')
            if st.button('Import saved drawings'):
                count=import_saved_drawings()
                st.session_state.document_notice=f'Added {count} saved drawings. Choose Process to update search.'
                st.rerun()
    for error in st.session_state.pop('upload_failures',[]):
        st.error(error)
    state=library_state()
    for error in state['errors']:
        log_event('library_read',error=error)
        st.error('A saved file could not be opened. Re-upload its original file.')
    documents=state['documents']
    if not documents:
        st.info('Your library starts here. Add files above, or import saved drawings.')
        return
    pending=[doc for doc in documents if not doc['chunks'] or doc.get('chunk_version') != CHUNK_VERSION]
    st.caption('Process prepares new files, improves saved passages and updates search. Existing extractions are reused. Images use a whole image; DWG layouts use 21 regions.')
    if st.button('Process',type='primary',disabled=not pending and bool(state['index'])):
        with st.status('Preparing your files…',expanded=True) as status:
            report=process_library(lambda name,done,total:st.write(
                'Updating search…' if name=='Updating search' else f'Preparing {done}/{total}: {name}'))
            status.update(label='Processing finished',state='complete',expanded=False)
        failures=[f'{name}: could not be prepared completely. Check Ollama and the file, then choose Process to retry.'
                  for name in report['failed']]
        if report['search_error']:
            failures.append('Files were kept, but search could not be updated. Check that Ollama and bge-m3 are available, then choose Process again.')
        st.session_state.upload_failures=failures
        st.session_state.document_notice=(f"Prepared {report['processed']} files. Ready files are available in Chat."
                                         if report['indexed'] else f"Prepared {report['processed']} files. Search is not ready yet.")
        st.rerun()
    st.caption(f"{len(documents)} files · {state['prepared']} prepared · {len(state['ready_ids'])} searchable")
    if state['index']:
        page_link('chat','Open Chat',icon=':material/chat_bubble:')
    elif state['prepared']:
        st.info('Choose Process to update search for your prepared files.')
    query=st.text_input('Find a file',placeholder='Search by file name')
    options={doc['id']:doc for doc in documents if query.casefold() in doc['name'].casefold()}
    if not options:
        st.info('No matching files.')
        return
    if st.session_state.get('selected_document') not in options:
        st.session_state.selected_document=next(iter(options))
    identifier=st.selectbox('Choose a file',list(options),key='selected_document',format_func=lambda key:options[key]['name'])
    document=options[identifier]
    st.header(document['name'])
    st.caption(document_status(document,state))
    preview,passages,details=st.tabs(['Text preview','Passages','File details'])
    with preview:
        pages=document.get('pages',[])
        if pages:
            def label(index):
                part=pages[index]
                return (part['sheet'] if part.get('drawing_id') else f"Sheet {part['sheet']}" if part.get('sheet')
                        else f"Page {part['page']}" if part.get('page') else 'Document text')
            number=st.selectbox('Page or section',range(len(pages)),format_func=label,key=f'part_{identifier}')
            part=pages[number]
            st.text(part['text'] or 'No readable text in this section.')
            if part.get('tiles'):
                with st.expander('View original source'):
                    for tile in part['tiles']:
                        image=Path(tile['image']).resolve()
                        if image.is_relative_to((Path(__file__).resolve().parent/'data').resolve()) and image.is_file():
                            st.image(str(image),caption=label(number),width='stretch')
                        else:
                            st.info('This source image is unavailable. Reprocess the file to restore it.')
        else:
            st.text(document['text'] or 'Choose Process to read this file.')
    with passages:
        if not document['chunks']:
            st.info('Prepared passages will appear after processing.')
        for chunk in document['chunks']:
            where=f" · {chunk['sheet']}" if chunk.get('sheet') else f" · page {chunk['page']}" if chunk.get('page') else ''
            with st.expander(f"Passage {chunk['number']}{where}"):
                st.text(chunk['text'])
    with details:
        st.caption('Original file: '+document['original_name'])
        st.download_button('Download original',base64.b64decode(document['content']),file_name=document['original_name'])
        with st.form(f'rename_{identifier}'):
            name=st.text_input('Display name',value=document['name'],max_chars=120)
            if st.form_submit_button('Save name'):
                change(lambda:storage.rename_document(document,name),'File renamed.')
        with st.expander('Reprocess this file'):
            st.caption('Reprocessing keeps the original and replaces the prepared text after extraction succeeds.')
            force=False
            if Path(document['original_name']).suffix.lower()=='.pdf':
                force=st.checkbox('Read every PDF page with Qwen',key=f'force_{identifier}')
            size=st.number_input('Words per passage',min_value=20,max_value=1000,value=document.get('chunk_size') or 150,step=10,key=f'size_{identifier}')
            overlap=st.number_input('Overlapping words',min_value=0,max_value=500,value=document.get('overlap') if document.get('overlap') is not None else 30,step=5,key=f'overlap_{identifier}')
            if st.button('Reprocess selected file'):
                try:
                    with st.spinner('Preparing this file…',show_time=True):
                        prepare_document(document,force,size,overlap)
                        try:
                            ready=refresh_search()
                        except Exception as error:
                            log_error('index_after_reprocess',error)
                            ready=False
                except Exception as error:
                    log_error('file_reprocess',error,document_id=identifier)
                    st.error('This file could not be prepared. The previous prepared version was kept. Check Ollama and try again.')
                else:
                    st.session_state.document_notice='File prepared and available in Chat.' if ready else 'File prepared. Choose Process to retry the search update.'
                    st.rerun()
        with st.expander('Remove file'):
            st.caption('Remove the file from this library and search. Extraction artifacts remain saved locally.')
            confirmed=st.checkbox('Remove this file from the library',key=f'delete_{identifier}')
            if st.button('Delete file',disabled=not confirmed):
                change(lambda:delete_from_library(document),'File removed. Choose Process if search needs updating.')
