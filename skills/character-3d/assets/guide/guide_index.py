"""Index a guide from its layout or a legacy PDF. Lookup only needs the stdlib."""
from hashlib import sha256
from pathlib import Path
import json
import re
import unicodedata


def fingerprint(path):
    h = sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def cover_subtitle(book):
    default = '' if 'AI 建模指导手册' in book['title'] else 'AI 建模指导手册'
    return book.get('subtitle', default).strip()


def guide_title(book):
    return ' · '.join(s for s in (book['title'].strip(), cover_subtitle(book)) if s)


def from_book(book):
    """Preserve the actual row/column and source crop, even if a picture is reused."""
    result = []
    used = set()

    def reserve(key):
        if not isinstance(key, str) or not key.strip() or key in used:
            raise ValueError(f'页或图缺少唯一编号：{key}')
        used.add(key)
        return key

    numbers = {p['id']: n for n, p in enumerate(book['pages'], 2)}

    def crossrefs(s):
        return re.sub(r'\{([^{}]+)\}', lambda m: str(numbers[m[1]]), s)

    # Working layouts and older books can still be indexed without a publication list.
    approved = book.get('approved_sources')
    model = book.get('model_source')
    if ('approved_sources' in book or 'model_source' in book) and not isinstance(approved, dict):
        raise ValueError('正式手册需要逐图登记 approved_sources')
    cover = dict(id='cover', title=guide_title(book), rows=[dict(figures=[book['cover']])])
    for n, page in enumerate([cover, *book['pages']], 1):
        key = reserve(page['id'])
        item = dict(page=n, id=key, title=page['title'], section=page.get('section', ''),
                    tags=page.get('tags', []), text=crossrefs(page.get('intro', '')), figures=[])
        for i, row in enumerate(page['rows'], 1):
            for j, fig in enumerate(row['figures'], 1):
                entry = {k: fig[k] for k in ('file', 'crop', 'role', 'view', 'tags',
                                             'scope', 'status', 'source') if k in fig}
                entry.update(id=reserve(fig.get('id', f'{key}.{i}.{j}')), row=i, column=j,
                             label=row.get('label', ''), caption=crossrefs(fig.get('caption', '')))
                entry.setdefault('role', '未标注')
                entry.setdefault('status', '待核')
                if approved is not None:
                    source = approved.get(fig['file'])
                    if (not source or source not in ('原画', model)
                            or entry['status'] != '生效' or entry.get('source', source) != source):
                        raise ValueError(f"{key} 的图片未通过本版选图核对：{fig['file']}")
                    entry['source'] = source
                item['figures'].append(entry)
        result.append(item)
    return result


def from_pdf(path):
    from pypdf import PdfReader
    titles = {}

    def collect(outline):
        for node in outline:
            if isinstance(node, list):
                collect(node)
            else:
                pos = pdf.get_destination_page_number(node)
                if pos is not None and pos >= 0:
                    titles.setdefault(pos, []).append(node.title)

    pages = []
    with path.open('rb') as stream:
        pdf = PdfReader(stream)
        collect(pdf.outline)
        for i, page in enumerate(pdf.pages):
            body = (page.extract_text() or '').strip()
            title = ' / '.join(titles.get(i, []))
            if not title:
                title = body.splitlines()[0][:90] if body else '待核图页'
            pages.append(dict(page=i+1, id=f'pdf-{i+1:03}', title=title, text=body,
                              figures=[], needs_visual=not body))
    return pages


def label_pages(pages, labels, digest):
    """Curated labels belong to exactly one PDF. Never infer a target from its title."""
    if labels['sha256'] != digest:
        raise ValueError('标注与 PDF 版本不符，请重新核对页码和图位')
    seen = set()
    for row in labels['pages']:
        number = row['page']
        if number in seen or not 1 <= number <= len(pages):
            raise ValueError(f'标注页码重复或越界：{number}')
        seen.add(number)
        target = pages[number-1]
        for key in ('id', 'tags', 'figures'):
            if key in row:
                target[key] = row[key]
    ids = set()
    for page in pages:
        for part in [page, *page['figures']]:
            key = part['id']
            if not key.strip() or key in ids:
                raise ValueError(f'标注需要唯一图号或页号：{key}')
            ids.add(key)


def write_index(source, out, book=None, replace=False, labels=None):
    source, out = Path(source).resolve(), Path(out).resolve()
    if not out.name.endswith('.index.json') or out == source:
        raise ValueError('索引请使用独立的 *.index.json 文件')
    if out.exists() and not replace:
        raise FileExistsError(f'索引已存在，换名或确认后用 --replace 更新：{out}')
    kind = source.suffix.lower()
    if kind not in {'.pdf', '.json'} or source.name.endswith('.index.json'):
        raise ValueError('输入应为 PDF 或 book.json')
    digest = fingerprint(source)
    if labels and (kind != '.pdf' or book is not None or labels.resolve() == out):
        raise ValueError('外部图位标注只配合旧 PDF 使用，请将标注和索引分开保存')
    if kind == '.json':
        book = json.loads(source.read_text(encoding='utf-8-sig'))
    pages = from_book(book) if book is not None else from_pdf(source)
    edition = str(book.get('edition', '')) if book else ''
    if labels:
        mapping = json.loads(labels.read_text(encoding='utf-8-sig'))
        label_pages(pages, mapping, digest)
        edition = str(mapping.get('edition', ''))
    needs = [p['page'] for p in pages if p.get('needs_visual')]
    data = dict(format=1, source=source.name if source.parent == out.parent else str(source),
                sha256=digest, edition=edition, mode='layout' if book else 'pdf-text',
                needs_visual=needs, pages=pages)
    if labels:
        data.update(labels=str(labels), labels_sha256=fingerprint(labels), mode='pdf-labeled')
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open('w' if replace else 'x', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return dict(index=str(out), pages=len(pages), figures=sum(len(p['figures']) for p in pages),
                sha256=data['sha256'], mode=data['mode'], needs_visual=needs)


def norm(value):
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', str(value)).casefold())


def find(index, words, key=None, page=None, limit=6):
    index = Path(index).resolve()
    data = json.loads(index.read_text(encoding='utf-8-sig'))
    source = (index.parent / data['source']).resolve()
    if data['format'] != 1 or fingerprint(source) != data['sha256']:
        raise ValueError('手册或版式已更换，请取当前版配套索引或重新建立索引')
    if 'labels' in data and fingerprint(Path(data['labels'])) != data['labels_sha256']:
        raise ValueError('图位标注已修改，请更新索引')
    terms = [norm(w) for w in words if norm(w)]
    if not (terms or key or page) or limit < 1 or (page is not None and page < 1):
        raise ValueError('请给关键词、--id 或 --page，页码和返回条数从 1 起算')
    ranked = []
    for item in data['pages']:
        if page and item['page'] != page:
            continue
        figures = item['figures']
        if key and item['id'] != key:
            figures = [f for f in figures if f['id'] == key]
            if not figures:
                continue
        title = norm([item['title'], item['id'], item.get('tags', [])])
        body = norm([item.get('section', ''), item['text']])
        matched = [f for f in figures if all(t in norm(f) or t in title or t in body for t in terms)]
        if not matched and not all(t in title or t in body for t in terms):
            continue
        score = sum(5 if t in title else 2 if any(t in norm(f) for f in matched) else 1 for t in terms)
        text = item['text']
        # Return a short excerpt near the first occurrence, keeping the printed page intact.
        flat = re.sub(r'\s+', '', text)
        pos = min((p for p in (norm(flat).find(t) for t in terms) if p >= 0), default=0)
        start = max(0, pos-24)
        hit = dict(page=item['page'], id=item['id'], title=item['title'],
                   excerpt=flat[start:start+126], figures=matched)
        if source.suffix.lower() == '.pdf':
            hit['url'] = source.as_uri() + f"#page={item['page']}"
        ranked.append((-score, item['page'], hit))
    return dict(source=str(source), sha256=data['sha256'], edition=data['edition'], mode=data['mode'],
                needs_visual=data['needs_visual'], total=len(ranked),
                hits=[row[2] for row in sorted(ranked)[:limit]])
