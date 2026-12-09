"""Drawing workshop functions shared in behavior with the CLI probe."""
from pathlib import Path
import math
import shutil
from drawing_common import write_json, read_json

def tile_boxes(width, height, size=1600, overlap=200):
    if width <= 0 or height <= 0 or not 0 <= overlap < size:
        raise ValueError('Invalid image dimensions or tile overlap.')
    for top in range(0, height, size-overlap):
        for left in range(0, width, size-overlap):
            yield left, top, min(left+size, width), min(top+size, height)
            if left+size >= width:
                break
        if top+size >= height:
            break

def ocr_images(image):
    import cv2
    import numpy as np
    from PIL import Image, ImageFilter, ImageOps

    gray = ImageOps.autocontrast(ImageOps.grayscale(image))
    darkened = gray.point(lambda value: 0 if value < 210 else 255)
    ink = 255 - np.asarray(darkened)
    # Long kernels target drawing rules rather than short minus signs or decimal points.
    horizontal = cv2.morphologyEx(ink, cv2.MORPH_OPEN,
                                  np.ones((1, max(100, image.width // 5)), np.uint8))
    vertical = cv2.morphologyEx(ink, cv2.MORPH_OPEN,
                                np.ones((max(100, image.height // 5), 1), np.uint8))
    mask = cv2.bitwise_or(horizontal, vertical)
    cleaned = Image.fromarray(255 - cv2.subtract(ink, mask))
    # Strengthen outline strokes by one pixel; keep the unmodified image for review.
    return {'original': image.copy(), 'darkened': darkened,
            'thickened': darkened.filter(ImageFilter.MinFilter(3)),
            'line_mask': Image.fromarray(mask),
            'cleaned': cleaned.filter(ImageFilter.MinFilter(3))}

def unrotate_point(x, y, width, height, angle):
    if angle == 0:
        return x, y
    if angle == 90:
        return width - y, x
    if angle == 180:
        return width - x, height - y
    if angle == 270:
        return y, height - x
    raise ValueError('OCR rotation must be 0, 90, 180, or 270 degrees.')

def vertical_regions(image, detections):
    """Find tall text boxes, plus character stacks missed by the normal OCR detector."""
    import cv2
    import numpy as np
    from PIL import ImageOps

    boxes, horizontal_words = [], []
    for polygon, _, _ in detections:
        xs, ys = zip(*polygon)
        box = (min(xs), min(ys), max(xs), max(ys))
        boxes.append(box)
        if box[2]-box[0] >= 1.2*(box[3]-box[1]):
            horizontal_words.append(box)
    ink = (np.asarray(ImageOps.grayscale(image)) < 128).astype('uint8') * 255
    joined = cv2.morphologyEx(ink, cv2.MORPH_CLOSE,
                             np.ones((max(12, min(40, image.height // 40)), 3), np.uint8))
    _, _, stats, _ = cv2.connectedComponentsWithStats(joined)
    for x, y, width, height, area in stats[1:]:
        if area >= 30 and .03 <= area / (width * height) <= .7:
            box = (int(x), int(y), int(x + width), int(y + height))
            # A narrow digit inside an already detected horizontal word is not vertical text.
            if not any(overlap(box, word) >= .6 for word in horizontal_words):
                boxes.append(box)
    candidates = []
    for x0, y0, x1, y1 in boxes:
        width, height = x1-x0, y1-y0
        if width < 8 or height < max(35, 1.3 * width) or width > image.width * .35:
            continue
        if height > image.height * .85:
            continue
        candidates.append([max(0, int(x0)-12), max(0, int(y0)-12),
                           min(image.width, int(x1)+12), min(image.height, int(y1)+12)])
    regions = []
    for box in sorted(candidates, key=lambda b: -(b[2]-b[0])*(b[3]-b[1])):
        if not any(overlap(box, previous) >= .6 for previous in regions):
            regions.append(box)
    return regions

def run_ocr(rendered, folder, args):
    import easyocr
    import numpy as np
    import pymupdf
    import torch
    from PIL import Image

    torch.set_num_threads(4)
    languages = args.languages.split(',')
    # Seed the local cache from existing models; do not silently change languages.
    args.model_dir.mkdir(parents=True, exist_ok=True)
    for source in (Path.home()/'.EasyOCR/model').glob('*.pth'):
        target = args.model_dir/source.name
        if not target.exists():
            shutil.copy2(source, target)
    reader = None
    character_support = {}
    records, tiles = [], []
    scale = args.dpi / 72
    tile_number = 0
    for rendering in rendered['layouts']:
        with pymupdf.open(rendering['pdf']) as pdf:
            page = pdf[0]
            width, height = math.ceil(page.rect.width*scale), math.ceil(page.rect.height*scale)
            for box in tile_boxes(width, height):
                tile_number += 1
                if tile_number > args.max_tiles:
                    raise ValueError('OCR tile limit reached. Resume with a larger --max-tiles or lower --dpi.')
                tile_dir = folder/f'tile_{tile_number:04}'
                tile_dir.mkdir(exist_ok=True)
                result_path = tile_dir/'result.json'
                if result_path.exists():
                    result = read_json(result_path)
                else:
                    if reader is None:
                        reader = easyocr.Reader(languages, gpu=False, model_storage_directory=str(args.model_dir),
                                                download_enabled=not args.no_download, verbose=False)
                        characters = getattr(reader, 'character', None)
                        character_support = {symbol: symbol in characters if characters is not None else None
                                             for symbol in ('Ø', 'ø', '⌀', '±', '°', '-', '.')}
                    print(f"    OCR {tile_number}: {rendering['layout']} {box}", flush=True)
                    clip = pymupdf.Rect(*(value/scale for value in box))
                    pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), clip=clip, alpha=False)
                    image_path = tile_dir/'image.png'
                    pix.save(image_path)
                    image = Image.frombytes('RGB', (pix.width, pix.height), pix.samples)
                    variants = ocr_images(image)
                    image_paths = {'original': str(image_path)}
                    for name in ('darkened', 'thickened', 'line_mask', 'cleaned'):
                        path = tile_dir/f'image_{name}.png'
                        variants[name].save(path)
                        image_paths[name] = str(path)
                    found, passes = [], []
                    selected_image = variants[args.ocr_image]

                    def recognize(crop_box, angle, region_number):
                        crop = selected_image.crop(crop_box)
                        rotated = crop.rotate(angle, expand=True)
                        rotated_path = Path(image_paths[args.ocr_image])
                        if region_number:
                            rotated_path = tile_dir/f'vertical_{region_number:02}_r{angle:03}.png'
                            rotated.save(rotated_path)
                        print(f'      Region {region_number}, rotation {angle} degrees', flush=True)
                        detections = reader.readtext(np.asarray(rotated), detail=1, paragraph=False,
                                                     canvas_size=1600)
                        passes.append({'rotation_degrees': angle, 'image': str(rotated_path),
                                       'crop_bbox': list(crop_box), 'detection_count': len(detections)})
                        for polygon, text, confidence in detections:
                            if not text.strip():
                                continue
                            points = [unrotate_point(float(x), float(y), crop.width, crop.height, angle)
                                      for x, y in polygon]
                            xs = [box[0]+crop_box[0]+x for x, y in points]
                            ys = [box[1]+crop_box[1]+y for x, y in points]
                            found.append({'text': text.strip(), 'method': 'ocr', 'layout': rendering['layout'],
                                          'bbox': [min(xs), min(ys), max(xs), max(ys)],
                                          'coordinate_system': f'Rendered layout pixels at {args.dpi} DPI',
                                          'confidence': float(confidence), 'tile': tile_number,
                                          'tile_image': str(image_path), 'ocr_image': str(rotated_path),
                                          'rotation_degrees': angle, 'ocr_region': region_number,
                                          'preprocessing': args.ocr_image, 'layout_preview': rendering['preview']})
                        return detections

                    normal = recognize((0, 0, pix.width, pix.height), 0, 0)
                    regions = vertical_regions(selected_image, normal)
                    if len(regions) > 32:
                        raise ValueError('More than 32 possible vertical regions in a tile. Inspect it before increasing OCR work.')
                    for region_number, crop_box in enumerate(regions, 1):
                        for angle in args.rotations:
                            if angle:
                                recognize(crop_box, angle, region_number)
                    result = {'tile': tile_number, 'layout': rendering['layout'], 'bbox': box,
                              'preprocessing': args.ocr_image, 'images': image_paths,
                              'recognizer_character_support': character_support,
                              'vertical_regions': regions, 'passes': passes, 'records': found}
                    write_json(result_path, result)
                tiles.append(str(result_path))
                character_support = result.get('recognizer_character_support', character_support)
                records.extend(result['records'])
    return {'languages': languages, 'dpi': args.dpi, 'preprocessing': args.ocr_image,
            'rotations': args.rotations, 'rotation_policy': 'normal pass plus likely vertical crops',
            'recognizer_character_support': character_support,
            'tile_overlap_pixels': 200, 'tiles': tiles, 'records': records,
            'low_confidence_count': sum(r['confidence'] < .6 for r in records),
            'warnings': ['Confidence is not a correctness probability. Check digits, ± signs, superscripts and table rows.',
                         'Line removal may erase parts of touching characters; thickening may merge small symbols.',
                         'Compare original and processed tiles. Disagreement between rotated passes requires review.']}

def overlap(first, second):
    x0, y0 = max(first[0], second[0]), max(first[1], second[1])
    x1, y1 = min(first[2], second[2]), min(first[3], second[3])
    intersection = max(0, x1-x0)*max(0, y1-y0)
    smaller = min(max(0, first[2]-first[0])*max(0, first[3]-first[1]),
                  max(0, second[2]-second[0])*max(0, second[3]-second[1]))
    return intersection / smaller if smaller else 0
