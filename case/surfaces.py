"""Make board maps from KiCad fabrication layers and face artwork from the fit model."""
import base64
from io import BytesIO
from pathlib import Path
import subprocess
import tempfile

from PIL import Image, ImageChops, ImageDraw, ImageFont

import watch as w
from watch import board


def png(image):
    data = BytesIO()
    image.save(data, 'PNG')
    return base64.b64encode(data.getvalue()).decode()


def plots():
    ppm = 40
    size = str(round(board.FRAME*ppm))
    left,top = round(-board.FRAME_X*ppm), round(-board.FRAME_Y*ppm)
    crop = left,top,left+round(w.W*ppm),top+round(w.H*ppm)
    layers = ['Cu', 'Mask', 'Silkscreen']
    maps = {}
    with tempfile.TemporaryDirectory() as folder:
        subprocess.run(['kicad-cli', 'pcb', 'export', 'svg', '--mode-multi',
                        '--check-zones', '--page-size-mode','2','--exclude-drawing-sheet',
                        '--black-and-white','--drill-shape-opt','0','-l',
                        ','.join(s+'.'+layer for s in 'FB' for layer in layers),
                        '-o',folder,board.HERE/'W1.kicad_pcb'], check=True)
        for side in 'FB':
            def layer(name):
                path = Path(folder)/f'W1-{side}_{name}.svg'
                data = subprocess.check_output(['rsvg-convert','-w',size,path])
                return Image.open(BytesIO(data)).getchannel('A').crop(crop)
            copper, openings, legend = map(layer, layers)
            gold = ImageChops.multiply(copper, openings)
            assert all(im.getextrema() == (0,255) for im in (copper,gold,legend))
            rgb = Image.new('RGB',copper.size,'#093334')
            rect = (0,0,*rgb.size)
            rgb.paste('#196254',rect,copper)
            rgb.paste('#f5c25c',rect,gold)
            rgb.paste('#fff8da',rect,legend)
            pen = ImageDraw.Draw(rgb)
            for r in board.route_rows():
                if r['kind'] == 'via':
                    pen.circle((float(r['x1'])*ppm,(w.H-float(r['y1']))*ppm),
                               board.RULES['drill']*ppm/2,'#102b27', '#428371',1)
            maps[side] = dict(image=png(rgb.quantize(64)), metal=png(gold.point(lambda i:i>128,'1')))
    return maps


def artwork(lens):
    # Print on the inside, leaving the LCD, optical sensors and indicator clear.
    lo,hi = w.bounds(lens)
    scale = 32
    def xy(x,y):
        return (x-lo[0])*scale,(hi[1]-y)*scale
    ink = Image.new('RGBA',tuple(round(t) for t in xy(hi[0],lo[1])), '#11262d')
    pen = ImageDraw.Draw(ink)
    x,y = xy(*w.ACTIVE)
    r = w.WINDOW*scale/2
    pen.rounded_rectangle((x-r-5,y-r-5,x+r+5,y+r+5),scale*.55,'#0000','#638280',3)
    for ref,part in board.PARTS.items():
        fp = part.item.footprint
        _,u,v,rotation = w.P[ref]
        if fp in ('VEML3328','APHF1608'):
            pen.circle(xy(u,v),scale*1.65,'#0000','#738782',3)
        if fp == 'EVQP7J01P' and rotation == 0:
            x,y = xy(hi[0]-1.2,v)
            pen.rounded_rectangle((x-9,y-57,x+9,y+57),9,'#f4c061')
    pen.text(xy(hi[0]-(hi[0]-lo[0])*.19,w.ACTIVE[1]),'W 1', '#e6efec',
             font=ImageFont.load_default(100), anchor='mm')
    display = Image.new('L',(768,768),220)
    pen = ImageDraw.Draw(display)
    pen.text((384,350),'10:08',30,font=ImageFont.load_default(242),anchor='mm')
    pen.text((384,535),'W   1',40,font=ImageFont.load_default(49),anchor='mm')
    return dict(ink=dict(image=png(ink)), lcd=dict(image=png(display)))


def finish_data(name, finish):
    roughness, metalness, opacity = .55,0,1
    if finish in ('tin','gold','foil','steel'):
        roughness,metalness = (.28 if finish=='gold' else .36),.88
    elif finish in ('F','B'):
        roughness,metalness = .41,.84
    elif finish == 'lcd':
        roughness,metalness = .34,.55
    elif finish in ('optic','ir','ink','Back'):
        roughness = .23
    elif finish in ('Lens','Guard','Collar') or name.endswith('skin') or name in ('Keys','Optics'):
        roughness,opacity = .11,.13 if finish=='Lens' else .26
    elif finish == 'webbing':
        roughness = .93
    return dict(roughness=roughness,metalness=metalness,opacity=opacity)
