"""Circle layout: the speaker's face in a raised circle over a background image (used by the motivation script).

compose(face_video, output, background, circle, ...) renders it with ffmpeg and keeps the face video's audio.
`circle` comes from the speaker's entry in src/speakers.json:
    {"crop": [size, x, y]}                 a square of the face video (after scaling to at most 720 px high)
    {"filter": "<ffmpeg filter>", "soft_edges": true}   anything else; soft_edges blurs the circle's sides
The geometry (990 px wide output, a 352 px circle at 590, 760) is what our published videos use.
Needs Pillow and ffmpeg.
"""
import json
from pathlib import Path
import subprocess
import tempfile

from PIL import Image, ImageDraw

WIDTH = 990                     # output width; the height follows the background's shape
CIRCLE_AT = (590, 760)          # top-left of the ring
OUTER, DIAMETER = 360, 352      # ring and face sizes


def _disk(mode, size, fill):
    big = Image.new(mode, (size * 4, size * 4))
    ImageDraw.Draw(big).ellipse((0, 0, size * 4 - 1, size * 4 - 1), fill=fill)
    return big.resize((size, size), Image.Resampling.LANCZOS)


def default_circle(face_video):
    """A centred square of the frame (top-aligned for portrait), for speakers with no circle set."""
    info = json.loads(subprocess.check_output([
        'ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height', '-of', 'json',
        str(face_video)]))['streams'][0]
    width, height = info['width'], info['height']
    span = min(width, height)
    return {'crop': [span, (width - span) // 2, 0]}


def compose(face_video, output, background, circle, preview=False):
    face_video, output, background = Path(face_video), Path(output), Path(background)
    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        rim = (OUTER - DIAMETER) // 2
        _disk('RGBA', OUTER, (250, 248, 241, 255)).save(work / 'ring.png')
        _disk('L', DIAMETER, 255).save(work / 'mask.png')
        edge = Image.new('L', (DIAMETER, 1))
        edge.putdata([round(255 * min(1, max(0, (43 - min(x, DIAMETER - 1 - x)) / 20))) for x in range(DIAMETER)])
        edge.resize((DIAMETER, DIAMETER), Image.Resampling.NEAREST).save(work / 'edge-mask.png')

        bw, bh = Image.open(background).size
        height = round(WIDTH * bh / bw / 2) * 2
        framing = circle.get('filter') or 'crop={0}:{0}:{1}:{2}'.format(*circle['crop'])
        soft = circle.get('soft_edges', False)
        face = f'[1:v]{framing},scale={DIAMETER}:{DIAMETER}:flags=lanczos,setsar=1,format=yuv420p'
        if soft:
            face += (',split[center][edges];[edges]gblur=sigma=7:steps=2[soft];'
                     '[4:v]format=gray[edgealpha];[soft][edgealpha]alphamerge=eof_action=repeat[softedges];'
                     '[center][softedges]overlay=shortest=1')
        x, y = CIRCLE_AT
        graph = (
            f'[0:v]scale={WIDTH}:{height}:flags=lanczos:out_color_matrix=bt709,'
            'setsar=1,format=yuv420p,loop=loop=-1:size=1:start=0,setpts=N/(25*TB)[bg];'
            '[2:v]format=yuva420p[ring];'
            f'[bg][ring]overlay={x}:{y}:eof_action=repeat[framed];'
            f'{face}[face];'
            '[3:v]format=gray[mask];[face][mask]alphamerge=eof_action=repeat[cutout];'
            f'[framed][cutout]overlay={x + rim}:{y + rim}:shortest=1[composite]'
        )
        args = [
            'ffmpeg', '-v', 'error', '-nostdin', '-y', '-filter_complex_threads', '2',
            '-framerate', '25', '-i', background, *(['-ss', '4'] if preview else []), '-i', face_video,
            '-i', work / 'ring.png', '-i', work / 'mask.png', *(['-i', work / 'edge-mask.png'] if soft else []),
            '-filter_complex', graph, '-map', '[composite]',
        ]
        if preview:
            args += ['-frames:v', '1', '-update', '1', output]
        else:
            args += ['-map', '1:a:0', '-c:a', 'copy', '-c:v', 'libx264', '-threads', '3', '-preset', 'fast',
                     '-crf', '17', '-pix_fmt', 'yuv420p', '-colorspace', 'bt709', '-color_primaries', 'bt709',
                     '-color_trc', 'bt709', '-movflags', '+faststart', output]
        subprocess.run([str(a) for a in args], check=True)
    return output
