"""Drawing workshop functions shared in behavior with the CLI probe."""
import logging

def render_layouts(document, folder):
    import pymupdf
    from ezdxf.addons.drawing import Frontend, RenderContext, config, layout
    from ezdxf.addons.drawing import pymupdf as backend_module

    outputs = []
    handler = logging.FileHandler(folder/'render.log', encoding='utf-8')
    logger = logging.getLogger('ezdxf')
    logger.addHandler(handler)
    try:
        for index, space in enumerate(document.layouts, 1):
            if not len(space):
                continue
            backend = backend_module.PyMuPdfBackend()
            settings = config.Configuration(background_policy=config.BackgroundPolicy.WHITE,
                                            color_policy=config.ColorPolicy.BLACK)
            Frontend(RenderContext(document), backend, config=settings).draw_layout(space, finalize=True)
            page = layout.Page(0, 0, layout.Units.mm, margins=layout.Margins.all(2),
                               max_width=1200, max_height=1200)
            pdf_bytes = backend.get_pdf_bytes(page)
            pdf_path = folder/f'layout_{index:02}.pdf'
            pdf_path.write_bytes(pdf_bytes)
            preview = folder/f'layout_{index:02}.png'
            with pymupdf.open(stream=pdf_bytes, filetype='pdf') as pdf:
                size = pdf[0].rect
                scale = min(1.0, 1800/max(size.width, size.height))
                pdf[0].get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False).save(preview)
            outputs.append({'layout': space.name, 'pdf': str(pdf_path), 'preview': str(preview),
                            'width_pt': size.width, 'height_pt': size.height,
                            'quality': 'UNVERIFIED: inspect the preview for missing content'})
    finally:
        logger.removeHandler(handler)
        handler.close()
    if not outputs:
        raise ValueError('No nonempty drawing layouts could be rendered.')
    return {'layouts': outputs, 'warnings': ['Generated PDFs are internal render artifacts, never input files.',
            'Inspect every preview and render.log. Rendering success does not prove all source content survived.']}
