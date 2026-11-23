"""Fail-closed production-page verification bound to an SMKit revision."""
import hashlib
import ipaddress
import os
import re
import shutil
import signal
import socket
import subprocess
import tempfile
import unicodedata
from urllib.parse import urljoin, urlsplit
import requests
from .verification import valid_url

MAX_BYTES=1_000_000

def render_with_chromium(url, executable=None):
    executable=executable or shutil.which('chromium') or shutil.which('chromium-browser') or shutil.which('google-chrome')
    if not executable: raise ValueError('LIVE_BROWSER_UNAVAILABLE')
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        sync_playwright=None
    if sync_playwright:
        try:
            with sync_playwright() as playwright:
                browser=playwright.chromium.launch(headless=True,executable_path=executable)
                context=browser.new_context(service_workers='block')
                page=context.new_page()
                page.goto(url,wait_until='domcontentloaded',timeout=30_000)
                page.wait_for_timeout(1_000)
                article=page.locator('article').first
                visible=article.count()>0 and article.is_visible()
                article_text=article.inner_text() if visible else ''
                stdout=page.content()
                context.close()
                browser.close()
        except Exception as error:
            raise ValueError('LIVE_BROWSER_RENDER_FAILED') from error
        if not stdout.strip(): raise ValueError('LIVE_BROWSER_RENDER_FAILED')
        if len(stdout.encode()) > MAX_BYTES: raise ValueError('LIVE_RENDERED_PAGE_TOO_LARGE')
        return {'html':stdout,'article_text':article_text,'article_visible':visible}
    with tempfile.TemporaryDirectory(prefix='smkit-browser-',ignore_cleanup_errors=True) as profile:
        process=subprocess.Popen([
            executable,'--headless','--disable-gpu','--disable-extensions',
            '--disable-background-networking','--disable-dev-shm-usage','--no-first-run',
            '--virtual-time-budget=10000',
            '--user-data-dir='+profile,'--dump-dom',url,
        ],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,start_new_session=True)
        try:
            stdout,_=process.communicate(timeout=30)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid,signal.SIGKILL)
            process.communicate()
            raise ValueError('LIVE_BROWSER_TIMEOUT')
    if process.returncode != 0 or not stdout.strip():
        raise ValueError('LIVE_BROWSER_RENDER_FAILED')
    if len(stdout.encode()) > MAX_BYTES: raise ValueError('LIVE_RENDERED_PAGE_TOO_LARGE')
    return {'html':stdout,'article_text':'','article_visible':False}

def _article_links(html,base_url):
    article=re.search(r'<article\b[^>]*>(.*?)</article>',html,re.I|re.S)
    if not article: return []
    links=[]
    for href in re.findall(r'<a\b[^>]+href=["\']([^"\']+)',article.group(1),re.I):
        if href.startswith(('#','mailto:')): continue
        target=urljoin(base_url,href)
        if target not in links: links.append(target)
    return links[:25]

def _link_reachable(url):
    current=url
    with requests.Session() as session:
        session.trust_env=False
        for _ in range(5):
            _public_https(current)
            response=session.head(current,timeout=(5,10),allow_redirects=False)
            if response.status_code == 405:
                response=session.get(current,timeout=(5,10),allow_redirects=False,stream=True)
            if response.status_code in (301,302,303,307,308):
                location=response.headers.get('Location')
                if not location: return False
                current=urljoin(current,location)
                continue
            return response.status_code not in (404,410) and response.status_code < 500
    return False

def _public_https(url, expected_host=None):
    if not valid_url(url): raise ValueError('LIVE_URL_INVALID')
    parsed=urlsplit(url); host=parsed.hostname
    if parsed.port not in (None,443): raise ValueError('LIVE_PORT_INVALID')
    if expected_host and host != expected_host: raise ValueError('LIVE_HOST_MISMATCH')
    addresses=socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
        raise ValueError('LIVE_ADDRESS_NOT_PUBLIC')
    return host

def verify_live(url,title,revision_hash,expected_host='www.buildwithabdallah.com',fetcher=None,renderer=None,link_checker=None,expected_body=None):
    result={'status':'HELD','publication_allowed':False,'distribution_allowed':False,
            'revision_hash':revision_hash,'url':url,'title':title,'reason_codes':[]}
    try:
        if not re.fullmatch(r'[a-f0-9]{64}',revision_hash): raise ValueError('REVISION_HASH_INVALID')
        _public_https(url,expected_host)
        if fetcher is None:
            with requests.Session() as session:
                session.trust_env=False
                response=session.get(url,timeout=(5,15),allow_redirects=False,stream=True)
                status=response.status_code; headers=dict(response.headers); chunks=[]; size=0
                for chunk in response.iter_content(8192):
                    size+=len(chunk)
                    if size>MAX_BYTES: raise ValueError('LIVE_PAGE_TOO_LARGE')
                    chunks.append(chunk)
                html=b''.join(chunks).decode('utf-8',errors='replace')
        else: status,headers,html=fetcher(url)
        if status != 200: result['reason_codes'].append('LIVE_HTTP_'+str(status))
        ctype=headers.get('Content-Type',headers.get('content-type',''))
        if 'text/html' not in ctype: result['reason_codes'].append('LIVE_CONTENT_TYPE_INVALID')
        rendered_result=renderer(url) if renderer else html
        rendered=rendered_result['html'] if isinstance(rendered_result,dict) else rendered_result
        if renderer: result['browser_rendered']=True
        if not renderer: result['reason_codes'].append('LIVE_BROWSER_NOT_CHECKED')
        from bs4 import BeautifulSoup
        article=BeautifulSoup(rendered,'lxml').find('article')
        visible_text=rendered_result.get('article_text','') if isinstance(rendered_result,dict) else ''
        visible=isinstance(rendered_result,dict) and rendered_result.get('article_visible') is True
        if not article or len(article.get_text(' ',strip=True))<80:
            result['reason_codes'].append('LIVE_ARTICLE_EMPTY')
        if not visible: result['reason_codes'].append('LIVE_ARTICLE_NOT_VISIBLE')
        if expected_body is None:
            result['reason_codes'].append('LIVE_EXPECTED_BODY_REQUIRED')
        elif visible:
            from markdown_it import MarkdownIt
            def normalized(text):
                return re.sub(r'\s+','',unicodedata.normalize('NFC',text))
            actual=normalized(visible_text)
            cursor=0
            tokens=MarkdownIt('commonmark',{'html':False}).enable('table').parse(expected_body)
            chunks=[]
            for token in tokens:
                if token.type=='inline':
                    chunk=''.join(child.content for child in token.children or []
                                  if child.type in ('text','code_inline','softbreak','hardbreak'))
                    if chunk.strip(): chunks.append(chunk)
                elif token.type in ('fence','code_block'):
                    chunks.append(token.content)
            if not chunks: result['reason_codes'].append('LIVE_EXPECTED_BODY_EMPTY')
            for chunk in chunks:
                target=normalized(chunk)
                position=actual.find(target,cursor)
                if position<0:
                    result['reason_codes'].append('LIVE_RENDERED_BODY_MISMATCH')
                    break
                cursor=position+len(target)
            else:
                if chunks: result['rendered_body_verified']=True
        marker=re.search(r'<meta[^>]+name=["\']smkit-content-hash["\'][^>]+content=["\']([a-f0-9]{64})["\']',html,re.I)
        if not marker or marker.group(1)!=revision_hash: result['reason_codes'].append('LIVE_REVISION_MISMATCH')
        canonical=re.search(r'<link[^>]+rel=["\']canonical["\'][^>]+href=["\']([^"\']+)',html,re.I)
        if not canonical or canonical.group(1).rstrip('/')!=url.rstrip('/'): result['reason_codes'].append('LIVE_CANONICAL_MISMATCH')
        if re.search(r'<meta[^>]+(?:name=["\']robots["\'][^>]+content=["\'][^"\']*noindex|content=["\'][^"\']*noindex[^>]+name=["\']robots)',html,re.I): result['reason_codes'].append('LIVE_NOINDEX')
        h1=re.findall(r'<h1\b[^>]*>(.*?)</h1>',rendered,re.I|re.S)
        strip=lambda s: re.sub(r'\s+',' ',BeautifulSoup(s,'lxml').get_text(' ',strip=True)).strip()
        if len(h1)!=1: result['reason_codes'].append('LIVE_H1_COUNT_INVALID')
        elif strip(h1[0]).casefold()!=title.strip().casefold(): result['reason_codes'].append('LIVE_TITLE_MISMATCH')
        if re.search(r'\b(TODO|TBD|FIXME|lorem ipsum|yourusername|your-repo)\b|example\.com',rendered,re.I): result['reason_codes'].append('LIVE_PLACEHOLDER')
        for href in re.findall(r'<a\b[^>]+href=["\']([^"\']+)',rendered,re.I):
            target=urljoin(url,href)
            if urlsplit(target).scheme not in ('http','https','mailto'): result['reason_codes'].append('LIVE_UNSAFE_LINK'); break
        checked=[]; broken=[]
        for target in _article_links(rendered,url):
            checked.append(target)
            try:
                reachable=(link_checker or _link_reachable)(target)
            except Exception:
                reachable=False
            if not reachable: broken.append(target)
        result['outbound_links_checked']=checked
        result['broken_outbound_links']=broken
        if broken: result['reason_codes'].append('LIVE_OUTBOUND_LINK_BROKEN')
        if not result['reason_codes']:
            result['status']='LIVE_VERIFIED'; result['distribution_allowed']=True
        result['html_sha256']=hashlib.sha256(html.encode()).hexdigest()
        if renderer: result['rendered_html_sha256']=hashlib.sha256(rendered.encode()).hexdigest()
    except ValueError as error: result['reason_codes']=[str(error)]
    except Exception as error: result['reason_codes']=['LIVE_CHECK_FAILED',type(error).__name__]
    return result
