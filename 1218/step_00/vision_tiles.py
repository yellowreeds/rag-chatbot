"""Broad tiles from the same rendering and grid used by the baseline OCR."""
import math
from pathlib import Path
import pymupdf
from drawing_ocr import tile_boxes
from drawing_common import read_json, write_json
from vision_store import digest


def prepare_tiles(rendered, baseline, folder):
    crops = []
    scale = 300/72
    for item in rendered['layouts']:
        with pymupdf.open(item['pdf']) as pdf:
            page = pdf[0]
            width, height = math.ceil(page.rect.width*scale), math.ceil(page.rect.height*scale)
            for box in tile_boxes(width, height, 1600, 200):
                number = len(crops)+1
                if number > 200:
                    raise ValueError('Drawing exceeds the 200-tile workshop limit.')
                path = folder/f'tile_{number:04}.png'
                clip = pymupdf.Rect(*(v/scale for v in box))
                page.get_pixmap(matrix=pymupdf.Matrix(scale,scale), clip=clip, alpha=False).save(path)
                crops.append({'id': f'tile_{number:04}', 'tile_number': number, 'layout': item['layout'],
                              'image': str(path), 'tile_image': str(path), 'tile_bbox': list(box),
                              'bbox': list(box), 'kind': 'tile', 'dpi': 300, 'rotation_degrees': 0})
    match_baseline(crops, baseline)
    write_json(folder/'tiles.json', crops)
    return crops


def match_baseline(crops, baseline):
    tiles = {tile['tile']: tile for tile in (read_json(path) for path in baseline['tiles'])}
    if set(tiles) != {crop['tile_number'] for crop in crops}:
        raise ValueError('The two tile inventories differ. Recreate the baseline.')
    for crop in crops:
        tile = tiles[crop['tile_number']]
        if (tile['layout'] != crop['layout'] or list(tile['bbox']) != crop['tile_bbox']
                or digest(tile['images']['original']) != digest(crop['image'])):
            raise ValueError(f"Original pixels or geometry differ for {crop['id']}.")
    return tiles
