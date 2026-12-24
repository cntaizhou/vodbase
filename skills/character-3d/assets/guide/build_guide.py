"""Copy with guide_index.py into the project alongside book.json and assets/."""
from collections import OrderedDict
from functools import lru_cache
from html import escape
from io import BytesIO
import json
import os
from pathlib import Path
import re

from pypdf import PdfReader
from reportlab import rl_config
from reportlab.lib.colors import HexColor
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph
from guide_index import cover_subtitle, from_book, guide_title, write_index

W, H, M = 600, 900, 38
WIDTH = W - 2 * M
INK, TEXT, ACCENT, RULE = map(HexColor, ('#242031', '#504D62', '#624A93', '#DCD8E6'))
ROOT = Path(__file__).resolve().parent


def build(book, root):
    from_book(book)  # Check the cover and every figure before opening any image.
    pages = book['pages']
    numbers = {p['id']: i for i, p in enumerate(pages, 2)}
    if len(numbers) != len(pages) or not pages or 'cover' in numbers:
        raise ValueError('至少需要一页正文。每页 id 唯一，cover 留作封面。')
    sections = OrderedDict()
    for page in pages:
        sections.setdefault(page['section'], page['id'])
    home = pages[0]['id']
    fonts = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts'
    for name, default in [('regular', 'msyh.ttc'), ('bold', 'msyhbd.ttc')]:
        font = book.get('fonts', {}).get(name)
        pdfmetrics.registerFont(TTFont(name, str(root / font if font else fonts / default)))
    rl_config.useA85 = 0
    data = BytesIO()
    c = Canvas(data, pagesize=(W, H), pageCompression=1)
    c.setTitle(guide_title(book))

    def label(x, y, s, width, size=13, color=INK, font='bold', right=False):
        if pdfmetrics.stringWidth(s, font, size) > width:
            raise ValueError(f'{key} 标题过长，请缩短文字或调整版式：{s}')
        c.setFillColor(color)
        c.setFont(font, size)
        (c.drawRightString if right else c.drawString)(x, H-y, s)

    def paragraph(s, width):
        s = re.sub(r'\{([^{}]+)\}', lambda m: str(numbers[m[1]]), s)
        style = ParagraphStyle('body', fontName='regular', fontSize=12.5, leading=19,
                               textColor=TEXT, wordWrap='CJK')
        linked = re.sub(r'\[([^\]\n]+)\]\((https?://[^\s()]+)\)',
                        r'<link href="\2" color="#624A93"><u>\1</u></link>', escape(s))
        p = Paragraph(linked, style)
        p.wrap(width, H)
        return p

    def line(y):
        c.setStrokeColor(RULE)
        c.setLineWidth(0.7)
        c.line(M, H-y, W-M, H-y)

    def jump(dest, x, y, w, h):
        c.linkRect('', dest, (x, H-y-h, x+w, H-y), thickness=0)

    @lru_cache(None)
    def dimensions(file):
        return ImageReader(str(file)).getSize()

    def frame(fig):
        file = root / 'assets' / fig['file']
        iw, ih = dimensions(file)
        l, t, r, b = fig.get('crop', [0, 0, iw, ih])
        if not (0 <= l < r <= iw and 0 <= t < b <= ih):
            raise ValueError(f'{key} 裁框超出原图：{file}')
        return file, iw, ih, l, t, r-l, b-t

    def picture(view, x, y, w, h):
        file, iw, ih, l, t, dw, dh = view
        scale = min(w/dw, h/dh)
        pw, ph = dw*scale, dh*scale
        left, bottom = x+(w-pw)/2, H-y-(h+ph)/2
        c.saveState()
        clip = c.beginPath()
        clip.rect(left, bottom, pw, ph)
        c.clipPath(clip, stroke=0)
        c.drawImage(str(file), left-l*scale, bottom-(ih-t-dh)*scale,
                    iw*scale, ih*scale, mask='auto')
        c.restoreState()

    def bookmark(title):
        c.bookmarkPage(key)
        c.addOutlineEntry(title, key)

    key = 'cover'
    bookmark(guide_title(book))
    picture(frame(book['cover']), M, M, WIDTH, 704)
    line(765)
    label(M, 811, book['title'], WIDTH, 28)
    subtitle = cover_subtitle(book)
    if subtitle:
        label(M, 845, subtitle, WIDTH, 15, ACCENT)
    jump(home, 0, 0, W, H)
    c.showPage()

    for page in pages:
        key = page['id']
        number = numbers[key]
        bookmark(f"{number:02}   {page['title']}")
        label(M, 34, book['title'], 310, 11)
        label(W-M, 34, page['section'], 200, 11, ACCENT, right=True)
        line(48)
        label(M, 90, page['title'], WIDTH, 26)
        y, end = 112, 834
        if page.get('intro'):
            intro = paragraph(page['intro'], WIDTH)
            intro.drawOn(c, M, H-y-intro.height)
            y += intro.height + 15

        if key == home:
            lines = (len(sections)+1)//2
            end -= 60 + lines*22
            line(end+12)
            label(M, end+39, '部件图录', WIDTH, 15)
            for i, (name, dest) in enumerate(sections.items()):
                x, top = M+(i//lines)*272, end+64+(i%lines)*22
                label(x, top, f'{numbers[dest]:02}', 30, 12, ACCENT)
                label(x+32, top, name, 219, 12)
                jump(dest, x, top-16, 251, 21)

        rows = page['rows']
        weights = [row.get('weight', 1) for row in rows]
        if not rows or min(weights) <= 0:
            raise ValueError(f'{key} 需要图组，weight 必须大于零')
        # Keep captions beside their pictures, even when a wide strip is shorter
        # than its allocated row. Put extra space between groups instead.
        layout = []
        for i, row in enumerate(rows):
            figures = row['figures']
            if not figures or not all(f.get('caption', '').strip() for f in figures):
                raise ValueError(f'{key} 第 {i+1} 组缺图或图注')
            width = (WIDTH+16)/len(figures)-16
            if width < 80:
                raise ValueError(f'{key} 第 {i+1} 组列数过多')
            views = [frame(fig) for fig in figures]
            captions = [paragraph(fig['caption'], width) for fig in figures]
            fixed = (25 if row.get('label') else 0)+max(p.height for p in captions)+9
            natural = max(width*dh/dw for *_, dw, dh in views)
            layout.append((views, captions, width, fixed, natural))
        available = end-y-26*(len(rows)-1)
        heights = [min(available*w/sum(weights)-fixed, natural)
                   for w, (_, _, _, fixed, natural) in zip(weights, layout)]
        # Share unused space with rows that can still grow.
        free = available-sum(h+g[3] for h,g in zip(heights, layout))
        for i in sorted(range(len(rows)), key=lambda j: layout[j][4]-heights[j], reverse=True):
            gain = min(free, layout[i][4]-heights[i])
            heights[i] += gain
            free -= gain
        gap = free / (len(rows)+1)
        y += gap
        for i, (row, (views, captions, width, fixed, _), height) in enumerate(zip(rows, layout, heights)):
            if height < 80:
                raise ValueError(f'{key} 第 {i+1} 组空间不足，请调行高或拆页')
            if i:
                line(y-13-gap/2)
            stop = y+fixed+height
            if row.get('label'):
                label(M, y+13, row['label'], WIDTH, 15, ACCENT)
                y += 25
            for j, (view, caption) in enumerate(zip(views, captions)):
                x = M+j*(width+16)
                picture(view, x, y, width, height)
                caption.drawOn(c, x, H-y-height-9-caption.height)
            y = stop+26+gap

        line(853)
        if key != home:
            label(M, 878, '返回图录', 100, 11, ACCENT, 'regular')
            jump(home, M, 856, 85, 33)
        label(W-M, 878, f'{number:02} / {len(pages)+1:02}', 115, 12, TEXT, right=True)
        c.showPage()
    c.save()

    pdf = PdfReader(data)
    if len(pdf.pages) != len(pages)+1 or len(pdf.outline) != len(pdf.pages):
        raise ValueError('页数和书签数不一致')
    for i, (page, entry) in enumerate(zip(pdf.pages, pdf.outline)):
        links = [pdf.get_page_number(a.get_object()['/Dest'][0].get_object())+1
                 for a in page.get('/Annots', []) if '/Dest' in a.get_object()]
        wanted = [numbers[d] for d in sections.values()] if i == 1 else [2]
        if pdf.get_destination_page_number(entry) != i or links != wanted:
            raise ValueError(f'第 {i+1} 页书签或跳转目标错误')
    return data.getvalue()


if __name__ == '__main__':
    book = json.loads((ROOT/'book.json').read_text(encoding='utf-8-sig'))
    result = build(book, ROOT)
    out = ROOT/'dist'/book.get('output', 'AI 建模指导手册.pdf')
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(result)
    saved = write_index(out, out.with_suffix('.index.json'), book=book, replace=True)
    print(json.dumps({'pdf': str(out), **saved}, ensure_ascii=False))
