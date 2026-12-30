"""Atualiza o site do Games da Resenha usando exclusivamente a API do YouTube."""
import os, json, re, shutil
from datetime import datetime, timezone, timedelta
from decimal import Decimal, ROUND_DOWN
from pathlib import Path
from html import escape
from urllib.parse import urlencode
from urllib.request import urlopen
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / '_site'
HANDLE = '@GamesDaResenhaa'

def api(resource, **params):
    key = os.environ.get('YOUTUBE_API_KEY')
    if not key: raise RuntimeError('Segredo YOUTUBE_API_KEY não configurado.')
    url = 'https://www.googleapis.com/youtube/v3/' + resource + '?' + urlencode({**params, 'key': key})
    try:
        with urlopen(url, timeout=25) as response:
            return json.load(response)
    except HTTPError as e:
        # Do not print URL, response body or credentials.
        raise RuntimeError(f'YouTube API: {resource}, HTTP {e.code}. Confira a chave, API e cotas.') from None
    except (URLError, TimeoutError, OSError, ValueError):
        raise RuntimeError(f'YouTube API: não foi possível consultar {resource}.') from None

def duration_seconds(value):
    # ISO 8601 durations from YouTube contentDetails.
    m = re.fullmatch(r'P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?', value or '')
    if not m:
        return 0
    days, hours, minutes, seconds = (int(x or 0) for x in m.groups())
    return days * 86400 + hours * 3600 + minutes * 60 + seconds


def playlist_ids(playlist):
    ids, token, seen = [], '', set()
    while True:
        params = dict(part='contentDetails', playlistId=playlist, maxResults=50)
        if token:
            params['pageToken'] = token
        page = api('playlistItems', **params)
        ids.extend(i['contentDetails']['videoId'] for i in page.get('items', []))
        token = page.get('nextPageToken')
        if not token:
            break
        if token in seen:
            raise RuntimeError('Paginação repetida.')
        seen.add(token)
    return list(dict.fromkeys(i for i in ids if valid_id(i)))


def video_details(ids):
    ids = list(dict.fromkeys(ids))
    for start in range(0, len(ids), 50):
        yield from api('videos', part='snippet,statistics,status,contentDetails,liveStreamingDetails',
                       id=','.join(ids[start:start+50])).get('items', [])


def video_record(v):
    return {'id': v['id'], 'title': v['snippet']['title'],
            'views': int(v['statistics']['viewCount'])}



def num(value):
    """Compact pt-BR counts; rank still uses the unrounded integer."""
    from decimal import Decimal, ROUND_HALF_UP
    n = max(0, int(value))
    if n < 1000:
        return str(n)
    divisor = 1000 if n < 1000000 else 1000000
    rounded = (Decimal(n) / divisor).quantize(Decimal('1') if divisor == 1000 and n >= 10000 else Decimal('0.1'), rounding=ROUND_HALF_UP)
    if divisor == 1000 and rounded >= 1000:
        divisor = 1000000
        rounded = (Decimal(n) / divisor).quantize(Decimal('1') if divisor == 1000 and n >= 10000 else Decimal('0.1'), rounding=ROUND_HALF_UP)
    label = format(rounded, 'f').removesuffix('.0').replace('.', ',')
    return label + (' mil' if divisor == 1000 else ' milhão' if rounded == 1 else ' milhões')
def valid_id(v): return isinstance(v,str) and bool(re.fullmatch(r'[A-Za-z0-9_-]{11}',v))


def retrieve():
    channels = api('channels', part='statistics,contentDetails', forHandle=HANDLE).get('items', [])
    if len(channels) != 1:
        raise RuntimeError('Não foi possível identificar o canal.')
    channel = channels[0]
    uploads = channel['contentDetails']['relatedPlaylists']['uploads']
    ids = playlist_ids(uploads)
    # A lista UULF pode classificar vídeos curtos convencionais, mas não é
    # uma interface documentada. Se falhar, usamos só vídeos acima de 3 min.
    regular = set()
    if uploads.startswith('UU'):
        try:
            regular = set(playlist_ids('UULF' + uploads[2:])) & set(ids)
        except RuntimeError:
            print('::warning::Playlist de vídeos convencionais indisponível; filtro por duração.')
    records = []
    for v in video_details(ids):
        vid = v.get('id')
        snippet = v.get('snippet', {})
        status = v.get('status', {})
        if (not valid_id(vid) or snippet.get('channelId') != channel['id']
                or status.get('privacyStatus') != 'public'
                or status.get('embeddable') is not True
                or snippet.get('liveBroadcastContent') in ('live', 'upcoming')
                or v.get('liveStreamingDetails')
                or 'viewCount' not in v.get('statistics', {})):
            continue
        duration = duration_seconds(v.get('contentDetails', {}).get('duration'))
        if duration <= 0 or (duration <= 180 and vid not in regular):
            continue
        records.append(video_record(v))
    records.sort(key=lambda v: (-v['views'], v['id']))
    if len(records) < 3:
        raise RuntimeError('Menos de três vídeos convencionais válidos; publicação preservada.')
    stats = channel['statistics']
    return dict(views=int(stats['viewCount']), subscribers=None if stats.get('hiddenSubscriberCount') else int(stats['subscriberCount']), videos=records[:7])

def stat(value, label, expires):
    value = max(0, value)
    divisor = 1000000 if value >= 1000000 else 1000 if value >= 1000 else 1
    decimals = 1 if divisor > 1 else 0
    count = (Decimal(value)/divisor).quantize(Decimal('0.1') if decimals else Decimal('1'), rounding=ROUND_DOWN)
    suffix = ' milhão' if divisor == 1000000 and count == 1 else ' milhões' if divisor == 1000000 else ' mil' if divisor == 1000 else ''
    shown = format(count, 'f').replace('.', ',')
    exact = f'{value:,}'.replace(',', '.')
    return f'<div class="stat-item" data-api-expires="{expires}"><strong class="stat-number" data-count="{count}" data-decimals="{decimals}" data-suffix="{suffix}" aria-label="{exact} {label.lower()}">+{shown}{suffix}</strong><span>{label}</span></div>'

def card(v, rank, expires):
    id = v['id']; title = escape(v['title'], quote=True)
    return f'<article class="video-card"><div class="video-image"><iframe id="youtube-{id}" name="youtube-{id}" src="https://www.youtube-nocookie.com/embed/{id}?rel=0&amp;playsinline=1" title="{title}" loading="lazy" referrerpolicy="strict-origin-when-cross-origin" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; fullscreen"></iframe></div><div class="video-text"><span class="rank">{rank:02}</span><div><h3><a href="https://www.youtube.com/watch?v={id}" target="_blank" rel="noopener noreferrer">{title}</a></h3><p data-api-expires="{expires}">{num(v['views'])} visualizações</p></div></div></article>'

def more_card(v, expires):
    id = v['id']; title = escape(v['title'], quote=True)
    return f"""<a class="reel-card" href="https://www.youtube.com/watch?v={id}" target="_blank" rel="noopener noreferrer"><div class="reel-image"><img src="https://i.ytimg.com/vi/{id}/maxresdefault.jpg" alt="" loading="lazy" decoding="async" width="1280" height="720" onerror="if(!this.dataset.fallback){{this.dataset.fallback=1;this.src='https://i.ytimg.com/vi/{id}/hqdefault.jpg';}}else{{this.hidden=true;}}"></div><div class="reel-label"><div class="reel-info"><h3>{title}</h3><span class="reel-views" data-api-expires="{expires}">{num(v['views'])} visualizações</span></div><svg class="icon" aria-hidden="true"><use href="#external"/></svg></div></a>"""

def replace_region(html, start, end, content):
    if html.count(start) != 1 or html.count(end) != 1:
        raise RuntimeError('Marcadores do HTML ausentes ou duplicados.')
    left, rest = html.split(start, 1)
    _, right = rest.split(end, 1)
    return left + start + content + end + right

def render(html, data, now):
    expiry = (now + timedelta(days=29)).isoformat()
    records = data['videos']
    stats = stat(data['views'], 'Visualizações no YouTube', expiry)
    if data['subscribers'] is not None:
        stats += stat(data['subscribers'], 'Inscritos no YouTube', expiry)
    html = replace_region(html, '<!-- STATS_START -->', '<!-- STATS_END -->', stats)
    html = replace_region(html, '<!-- VIDEO_GRID_START -->', '<!-- VIDEO_GRID_END -->',
                          '<div class="video-grid" data-api-expires="'+expiry+'">' + ''.join(card(v, i, expiry) for i,v in enumerate(records[:3],1)) + '</div>')
    html = replace_region(html, '<!-- MORE_GRID_START -->', '<!-- MORE_GRID_END -->',
                          '<div class="reel-grid" data-api-expires="'+expiry+'">' + ''.join(more_card(v, expiry) for v in records[3:]) + '</div>')
    return html

def main():
    # Se a API falhar, não sobrescrever uma publicação válida com números antigos.
    try:
        data = retrieve()
    except (RuntimeError, KeyError, TypeError, ValueError) as e:
        raise SystemExit(str(e) if isinstance(e, RuntimeError) else 'Resposta inesperada da API.') from None
    html = render((ROOT/'index.html').read_text(encoding='utf-8'), data, datetime.now(timezone.utc))
    if OUT.exists(): shutil.rmtree(OUT)
    OUT.mkdir()
    for name in ('404.html','styles.css','script.js','privacidade.html'):
        shutil.copy2(ROOT/name, OUT/name)
    shutil.copytree(ROOT/'assets', OUT/'assets')
    (OUT/'.nojekyll').touch()
    (OUT/'index.html').write_text(html, encoding='utf-8')
    print('Site preparado com ranking e estatísticas atualizados.')

if __name__ == '__main__':
    main()
