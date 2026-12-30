"""VIDASMERC link-in-bio page generator. Lives in the page's own repository (folder gen/).

  python gen/build.py            -> rebuild index.html from gen/links.json
  python gen/build.py --update   -> also read the YouTube channel (yt-dlp, metadata only) and add new long uploads
                                    (>= auto_add_min_minutes, newer than "auto_add_after", not in "exclude")
  python gen/build.py --button   -> what the button on GitHub does: env LINK, GUEST, TITLE, REMOVE

GitHub runs it by itself: .github/workflows/dodaj.yml (every hour, and by the button).
Edit links.json by hand to rename guests/titles, reorder, or remove episodes."""
import json, os, re, sys, html, subprocess, urllib.parse, urllib.request

for _s in (sys.stdout, sys.stderr):      # the Windows console code page cannot print Polish letters
    if hasattr(_s, 'reconfigure'): _s.reconfigure(encoding='utf-8', errors='replace')

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = os.path.join(HERE, 'links.json')
SITE = os.path.dirname(HERE)


def load():
    with open(CFG, encoding='utf-8') as f: return json.load(f)


def save(c):
    with open(CFG, 'w', encoding='utf-8', newline='\n') as f: json.dump(c, f, ensure_ascii=False, indent=2)


def channel(c):
    """Public videos of the channel, newest first. Raises RuntimeError when YouTube does not answer."""
    out = subprocess.run([sys.executable, '-m', 'yt_dlp', '--flat-playlist', '-J',
                          '--extractor-args', 'youtube:lang=pl', c['channel_videos']],
                         capture_output=True, text=True, encoding='utf-8')
    entries = json.loads(out.stdout)['entries'] if not out.returncode else []
    if not entries: raise RuntimeError('YouTube channel not readable: ' + out.stderr[-500:])
    return entries


def split_title(t):
    """'title | guest' or 'guest / title' -> (guest, title); no divider -> ('', title)"""
    t = ' '.join(t.split())
    if '|' in t:
        title, guest = t.rsplit('|', 1)
        return guest.strip(), title.strip()
    if ' / ' in t:
        guest, title = t.split(' / ', 1)
        return guest.strip(), title.strip()
    return '', t


def insert(c, item, entries):
    """Put the episode where it stands on the channel (newest first), leaving the order of the others alone."""
    pos = {e['id']: n for n, e in enumerate(entries)}
    me = pos.get(item['id'], -1)
    at = next((n for n, i in enumerate(c['interviews']) if pos.get(i['id'], -1) > me), 0 if me < 0 else len(c['interviews']))
    c['interviews'].insert(at, item)


def update(c, entries=None):
    entries = entries or channel(c)
    listed = {i['id'] for i in c['interviews']}
    skip = listed | set(c.get('exclude', []))
    ids = [e['id'] for e in entries]
    anchor = c.get('auto_add_after')
    end = ids.index(anchor) if anchor in ids else next((n for n, v in enumerate(ids) if v in listed), 0)
    n = 0
    for e in entries[:end]:
        if e['id'] in skip or (e.get('duration') or 0) < c['auto_add_min_minutes'] * 60: continue
        guest, title = split_title(e['title'])
        insert(c, {'id': e['id'], 'guest': guest, 'title': title}, entries)
        print('NEW:', e['id'], e['title'])
        n += 1
    minutes(c, entries)
    save(c)
    if not n: print('no new interviews')


def minutes(c, entries):
    dur = {e['id']: e.get('duration') for e in entries}
    for i in c['interviews']:
        if dur.get(i['id']): i['min'] = round(dur[i['id']] / 60)


def video_id(link):
    link = link.strip()
    m = re.search(r'(?:v=|youtu\.be/|/shorts/|/live/|/embed/|/video/)([A-Za-z0-9_-]{11})(?![A-Za-z0-9_-])', link)
    if m: return m.group(1)
    if re.fullmatch(r'[A-Za-z0-9_-]{11}', link): return link
    sys.exit('To nie jest link do filmu na YouTube / это не ссылка на видео YouTube: ' + link)


def button(c, link, guest='', title='', remove=False):
    """Add one video by its link, correct the text of a listed one, or take it off the page."""
    v = video_id(link)
    guest, title = ' '.join(guest.split()), ' '.join(title.split())
    old = next((i for i in c['interviews'] if i['id'] == v), None)
    if remove:
        if old and len(c['interviews']) == 1: sys.exit('the last episode cannot be removed')
        c['interviews'] = [i for i in c['interviews'] if i['id'] != v]
        if v not in c['exclude']: c['exclude'].append(v)      # so that the hourly check does not bring it back
        print('REMOVED:', v)
    elif old:
        old['guest'], old['title'] = guest or old['guest'], title or old['title']
        print('CHANGED:', v, '-', old['guest'], '-', old['title'])
    else:
        q = urllib.parse.urlencode({'format': 'json', 'url': yt(v)})
        try:
            with urllib.request.urlopen('https://www.youtube.com/oembed?' + q, timeout=30) as r: name = json.load(r)['title']
        except OSError as e:
            sys.exit(f'YouTube nie pokazuje tego filmu (prywatny?) / видео не найдено или закрыто: {v} ({e})')
        g, t = split_title(name)
        try: entries = channel(c)
        except RuntimeError as e: print(e); entries = []
        insert(c, {'id': v, 'guest': guest or g, 'title': title or t}, entries)
        minutes(c, entries)
        c['exclude'] = [x for x in c['exclude'] if x != v]
        print('ADDED:', v, '-', guest or g, '-', title or t)
    save(c)


E = html.escape


def yt(id_):
    return f'https://www.youtube.com/watch?v={id_}'


def card(i, big=False):
    m = f"<span class=dur>{i['min']} min</span>" if i.get('min') else ''
    thumb = f"https://i.ytimg.com/vi/{i['id']}/{'maxresdefault' if big else 'hqdefault'}.jpg"
    return f'''<a class="ep{' big' if big else ''}" href="{yt(i['id'])}" data-yt="watch?v={i['id']}">
  <div class=th><img loading="{'eager' if big else 'lazy'}" src="{thumb}" onerror="this.onerror=null;this.src='https://i.ytimg.com/vi/{i['id']}/hqdefault.jpg'" alt="">{m}</div>
  <div class=tx>{'<span class=new>nowy odcinek</span>' if big else ''}{'<b>' + E(i['guest']) + '</b>' if i['guest'] else ''}<i>{E(i['title'])}</i></div>
</a>'''


def build(c):
    eps = c['interviews']
    first, rest = eps[0], eps[1:]
    with open(os.path.join(HERE, 'template.html'), encoding='utf-8') as f: t = f.read()
    t = (t.replace('{{LATEST}}', card(first, True))
          .replace('{{EPISODES}}', '\n'.join(card(i) for i in rest))
          .replace('{{COUNT}}', str(len(eps)))
          .replace('{{CHANNEL}}', c['channel'])
          .replace('{{INSTAGRAM}}', c['instagram'])
          .replace('{{EMAIL}}', c['email'])
          .replace('{{PORTFOLIO}}', yt(c['portfolio']))
          .replace('{{PORTFOLIO_ID}}', c['portfolio'])
          .replace('{{LINKEDIN}}', c['linkedin'])
          .replace('{{NAME_UP}}', E(c['name'].upper()))
          .replace('{{NAME}}', E(c['name']))
          .replace('{{ROLE}}', E(c['role']))
          .replace('{{SERVICES}}', E(c['services']).replace(' · ', '&nbsp;&nbsp;·&nbsp;&nbsp;'))
          .replace('{{PHONE_TEL}}', c['phone'].replace(' ', ''))
          .replace('{{PHONE}}', E(c['phone']))
          .replace('{{CITY_UP}}', E(c['city'].upper())))
    if not c.get('phone'):   # phone left empty -> drop the call button and the number
        t = re.sub(r'<!--PHONE-->.*?<!--/PHONE-->', '', t, flags=re.S).replace('{{CT_CLASS}}', ' solo')
    t = t.replace('<!--PHONE-->', '').replace('<!--/PHONE-->', '').replace('{{CT_CLASS}}', '')
    os.makedirs(SITE, exist_ok=True)
    with open(os.path.join(SITE, 'index.html'), 'w', encoding='utf-8', newline='\n') as f: f.write(t)
    print('built', os.path.join(SITE, 'index.html'), '-', len(eps), 'interviews')


def publish():   # site/ is a git repo -> github.com/vidasmerc/LINKS-YT (GitHub Pages)
    g = lambda *a: subprocess.run(['git', '-C', SITE, *a]).returncode
    g('add', '-A')
    if g('diff', '--cached', '--quiet') and g('commit', '-m', 'update links'): return False
    if g('push'): return False           # also sends a commit left over from an earlier failed push
    print('published: https://vidasmerc.github.io/LINKS-YT/ (live in ~1 min)')
    return True


if __name__ == '__main__':
    cfg = load()
    env = lambda k: os.environ.get(k, '').strip()
    if '--button' in sys.argv and env('LINK'):
        button(cfg, env('LINK'), env('GUEST'), env('TITLE'), env('REMOVE') == 'true')
    elif '--update' in sys.argv or '--button' in sys.argv:
        try: update(cfg)
        except RuntimeError as e:      # YouTube sometimes refuses GitHub; the next hour tries again
            print('::warning::' + str(e).replace('\n', ' '))
    build(cfg)
    if '--publish' in sys.argv and not publish(): sys.exit('NOT published, see the git message above')
