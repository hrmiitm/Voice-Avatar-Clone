from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys

from PIL import Image, ImageDraw

stage = Path(sys.argv[1])
mode = sys.argv[2]
background = Path('clip/motivation-image.png')
video_root = stage / 'native'
display_width, display_height = 990, 1238
circle_x, circle_y = 590, 760
outer_size, diameter = 360, 352
rim = (outer_size - diameter) // 2
crops = {
    'anand': (486, 208, 0),
    'ankor': (632, 172, 0),
    'ankor2': (610, 194, 0),
    'carlton': (540, 0, 34),
    'jk': (632, 104, 8),
    'rajkumar': (540, 0, 114),
    'trump': (594, 144, 0),
}

def disk(mode, size, fill):
    oversample = 4
    shape = Image.new(mode, (size * oversample, size * oversample))
    draw = ImageDraw.Draw(shape)
    draw.ellipse((0, 0, size * oversample - 1, size * oversample - 1), fill=fill)
    return shape.resize((size, size), Image.Resampling.LANCZOS)

ring = stage / 'ring.png'
mask = stage / 'mask.png'
disk('RGBA', outer_size, (250, 248, 241, 255)).save(ring)
disk('L', diameter, 255).save(mask)
edge_mask = stage / 'edge-mask.png'
edge_strip = Image.new('L', (diameter, 1))
edge_strip.putdata([
    round(255 * min(1, max(0, (43 - min(x, diameter - 1 - x)) / 20)))
    for x in range(diameter)
])
edge_strip.resize((diameter, diameter), Image.Resampling.NEAREST).save(edge_mask)


def compose(name):
    span, x, y = crops[name]
    framing = f'crop={span}:{span}:{x}:{y}'
    if name == 'rajkumar':
        framing = 'crop=540:612:0:72,pad=612:612:36:0,fillborders=left=36:right=36:mode=smear'
    face_filter = f'[1:v]{framing},scale={diameter}:{diameter}:flags=lanczos,setsar=1,format=yuv420p'
    if name == 'rajkumar':
        face_filter += (
            ',split[center][edges];[edges]gblur=sigma=7:steps=2[soft];'
            '[4:v]format=gray[edgealpha];[soft][edgealpha]alphamerge=eof_action=repeat[softedges];'
            '[center][softedges]overlay=shortest=1'
        )
    graph = (
        f'[0:v]scale={display_width}:{display_height}:flags=lanczos:out_color_matrix=bt709,'
        'setsar=1,format=yuv420p,loop=loop=-1:size=1:start=0,setpts=N/(25*TB)[bg];'
        '[2:v]format=yuva420p[ring];'
        f'[bg][ring]overlay={circle_x}:{circle_y}:eof_action=repeat[framed];'
        f'{face_filter}[face];'
        '[3:v]format=gray[mask];[face][mask]alphamerge=eof_action=repeat[cutout];'
        f'[framed][cutout]overlay={circle_x + rim}:{circle_y + rim}:shortest=1[composite]'
    )
    source = video_root / f'{name}-motivation.mp4'
    seek = ['-ss', '4'] if mode == 'preview' else []
    args = [
        'ffmpeg', '-v', 'error', '-nostdin', '-y', '-filter_complex_threads', '2',
        '-framerate', '25', '-i', background, *seek, '-i', source, '-i', ring, '-i', mask,
        *(['-i', edge_mask] if name == 'rajkumar' else []), '-filter_complex', graph, '-map', '[composite]',
    ]
    if mode == 'preview':
        output = stage / 'previews' / f'{name}.png'
        args += ['-frames:v', '1', '-update', '1', output]
    else:
        output = stage / 'exports' / source.name
        args += [
            '-map', '1:a:0', '-c:a', 'copy', '-c:v', 'libx264', '-threads', '3',
            '-preset', 'fast', '-crf', '17', '-pix_fmt', 'yuv420p', '-colorspace', 'bt709',
            '-color_primaries', 'bt709', '-color_trc', 'bt709', '-movflags', '+faststart', output,
        ]
    subprocess.run(args, check=True)
    print(output, flush=True)

with ThreadPoolExecutor(max_workers=2) as pool:
    list(pool.map(compose, sys.argv[3:] or crops))
