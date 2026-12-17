"""Page-aware extraction: native text where available, Qwen for visual text."""
from pathlib import Path
from processing import extract_text
from vision_extraction import VisionExtractor

MAX_PAGES = 50


def recognize_image(content):
    return VisionExtractor().image(content, {})['text']


def extract_pages(name, content, force_ocr=False):
    suffix = Path(name).suffix.lower()
    reader = VisionExtractor()
    if suffix in {'.png','.jpg','.jpeg'}:
        result = reader.image(content, {'name': name, 'page': 1})
        pages = [{'page':1, **result}]
    elif suffix == '.xlsx':
        from spreadsheet import extract_sheets
        pages = extract_sheets(content)
    elif suffix == '.pdf':
        import pymupdf
        pages = []
        with pymupdf.open(stream=content,filetype='pdf') as document:
            if document.needs_pass:
                raise ValueError('Use an unprotected PDF.')
            if len(document)>MAX_PAGES:
                raise ValueError('Use a PDF with at most 50 pages.')
            for number,page in enumerate(document,1):
                text = page.get_text('text').strip()
                result = ({'text':text,'method':'PDF text'} if text and not force_ocr else
                          reader.pdf_page(page,{'name':name,'page':number}))
                pages.append({'page':number,**result})
    else:
        pages = [{'page':None,'text':extract_text(name,content),'method':'Native text'}]
    if not any(page['text'].strip() for page in pages):
        raise ValueError('No readable text found. Try a clearer image or another document.')
    from material_capture import capture
    capture("extraction", {"name":name,"pages":pages,"text":"\n\n".join(page["text"] for page in pages)})
    return pages
