"""Brave web discovery: unverified product leads, never nutrition records."""
import html
import logging
import os
import re
from urllib.parse import urlparse

import requests
from product_matching import match_words, one_edit, supported_correction, domain_matches_brand

logger = logging.getLogger(__name__)
BRAVE_ENDPOINT = 'https://api.search.brave.com/res/v1/web/search'
STOP = {'pack','packet','packs','g','gm','grams','kg','ml',
        'food','foods','the','and','of','with','new','nutrition','ingredients'}
GENERIC = {'cookie','biscuit','millet','snack','chips','flakes','mix','chocolate','milk','classic','premium','original','crunch','dry','fruit','fruits','chip','flake','biscuit','snacks'}


def _tokens(text):
    words = re.findall(r'[a-z0-9]+', text.casefold())
    return [w[:-1] if len(w)>4 and w.endswith('s') and not w.endswith('ss') else w
            for w in words if w not in STOP and not w.isdigit()]


def _clean(value):
    return html.unescape(re.sub(r'<[^>]*>', '', str(value or ''))).strip()


def _queries(name):
    words = name.split()
    simplified = ' '.join(w for w in words if w.casefold() not in STOP)
    options = [name, ' '.join(words[1:]) if len(words)>=3 else name, simplified, ' '.join(words[:2]),
               ' '.join([words[0], *words[-2:]]) if len(words)>2 else name]
    return list(dict.fromkeys(q for q in options if len(q)>1))[:4]


SOCIAL = {'instagram.com','facebook.com','tiktok.com','youtube.com','x.com','twitter.com','pinterest.com'}

def classify_lead(name, title, snippet, parsed):
    requested = set(_tokens(name))
    distinctive = requested - GENERIC
    title_words = set(_tokens(title))
    combined = title_words | set(_tokens(snippet))
    host = parsed.hostname.lower().removeprefix('www.')
    if any(host == h or host.endswith('.'+h) for h in SOCIAL | {'judge.me'}) or re.search(r"/(?:recipes?|recipe-collection|reviews?)(?:/|$)",parsed.path,re.I):
        return None
    # Domain label is only a discovery hint, never proof of ownership.
    label = host.split('.')[0]
    for word in title_words:
        if domain_matches_brand(host, word) and any(one_edit(w,word) or w==word for w in distinctive):
            label = word
            break
    anchors = distinctive & combined
    pairs = [(w,label) for w in distinctive if one_edit(w,label)]
    domain_exact = label in distinctive
    domain_fuzzy = len(pairs)==1 and (len(requested & combined)>=2 or bool(anchors - {pairs[0][0]})) and label in title_words
    if (domain_exact and anchors) or domain_fuzzy:
        hints = dict(pairs) if domain_fuzzy and not domain_exact else {}
        matched_title = (requested & title_words) | set(hints)
        if len(matched_title) >= min(3, len(requested)) and len(matched_title) / len(requested) >= 0.6 and parsed.path not in ('', '/') and not any(x in parsed.path.lower() for x in ('/blog', '/collections/', '/pages/')):
            return 'product', hints, len(matched_title) / len(requested)
        return 'manufacturer', hints, 1.0 if domain_exact else 0.9
    exact, hints = match_words(requested, combined)
    matched = exact | set(hints)
    if not requested or len(matched)<min(2,len(requested)) or len(matched)/len(requested)<0.6:
        return None
    if distinctive and not (distinctive & exact):
        return None
    score = (len(exact)+0.65*len(hints))/len(requested)
    # Snippet-only matches are evidence for discovery, not extraction targets.
    if not (distinctive & title_words) and distinctive:
        if len(matched)==len(requested):
            return 'identity', hints, score
        return None
    return 'product', hints, score

def source_priority(candidate):
    return {'manufacturer':0,'product':1,'identity':2}.get(candidate.get('lead_type'),1)


def diverse_candidates(candidates):
    ordered = sorted(candidates, key=lambda c: (source_priority(c), -c['match_score'], urlparse(c['url']).path not in ('', '/')))
    result = []
    for priority in (0, 1, 2):
        seen = set(); repeat = []
        for candidate in ordered:
            if source_priority(candidate) != priority:
                continue
            host = candidate['domain'].lower().removeprefix('www.')
            if host in seen:
                repeat.append(candidate)
            else:
                result.append(candidate); seen.add(host)
        if priority != 0: result.extend(repeat)
    return result


def discover_web_products(product_name: str, limit: int = 12) -> dict:
    api_key = os.getenv('BRAVE_SEARCH_API_KEY', '').strip()
    if not api_key:
        return {'status':'not_configured','candidates':[], 'message':'Set BRAVE_SEARCH_API_KEY.'}
    name = ' '.join(product_name.split())[:160]
    requested = set(_tokens(name))
    if len(name)<2 or not requested:
        return {'status':'invalid_query','candidates':[], 'message':'Enter a product name.'}
    distinctive = requested - GENERIC
    limit = max(1, min(limit, 15))
    candidates, seen, diagnostics = [], set(), []
    successful = 0
    queries = _queries(name)
    for index in range(len(queries)):
        query = queries[index]
        logger.debug('Brave query: %s', query)
        try:
            response = requests.get(BRAVE_ENDPOINT,
                headers={'Accept':'application/json','X-Subscription-Token':api_key},
                params={'q':query,'count':20,'spellcheck':1,'search_lang':'en','country':'IN'},
                timeout=(5,12))
            response.raise_for_status()
            payload = response.json()
            results = payload.get('web', {}).get('results', [])
            if not isinstance(results, list):
                raise ValueError('Unexpected results format')
        except (requests.RequestException, ValueError, AttributeError) as exc:
            status = getattr(getattr(exc, 'response', None), 'status_code', None)
            logger.warning('Brave search failed: %s (HTTP %s)', type(exc).__name__, status)
            diagnostics.append({'query':query,'status':'unavailable','http_status':status})
            if status in (401,403,429):
                break
            continue
        successful += 1
        accepted = rejected = duplicates = 0
        logger.debug('Brave raw results: %s', len(results))
        for item in results:
            if not isinstance(item, dict):
                rejected += 1
                continue
            title = _clean(item.get('title'))[:240]
            snippet = _clean(item.get('description'))[:500]
            url = str(item.get('url') or '')
            # Avoid logging external page content.
            try:
                parsed = urlparse(url)
                valid = parsed.scheme == 'https' and parsed.hostname and not parsed.username and not parsed.password
            except ValueError:
                valid = False
            lead = classify_lead(name, title, snippet, parsed) if valid else None
            if not lead:
                rejected += 1
                continue
            lead_type, corrections, score = lead
            if url in seen:
                duplicates += 1
                continue
            seen.add(url)
            accepted += 1
            candidates.append({'title':title,'url':url,'domain':parsed.hostname,
                'snippet':snippet,'source_type':'web_search','verification_status':'unverified',
                'nutrition_per_100g':None,'match_score':round(score,3), 'spelling_hints':corrections, 'lead_type':lead_type})
        if index == 0 and len(queries)>1:
            correction = supported_correction(name,candidates)
            if correction and correction['suggested_product'] not in queries:
                queries[1] = correction['suggested_product']
        diagnostics.append({'query':query,'status':'success','raw_results':len(results),
                            'accepted':accepted,'rejected':rejected,'duplicates':duplicates})
        logger.debug('Brave accepted=%s rejected=%s duplicates=%s', accepted, rejected, duplicates)
        if len(candidates)>=limit and len({c['domain'].removeprefix('www.') for c in candidates if source_priority(c)==0})>=5:
            break
    candidates = diverse_candidates(candidates)
    raw_count = sum(d.get('raw_results',0) for d in diagnostics)
    reason = ('candidates_found' if candidates else 'search_unavailable' if not successful
              else 'filtered_out' if raw_count else 'no_raw_results')
    return {'status':'success' if successful else 'unavailable','candidates':candidates[:limit],
            'reason':reason,'diagnostics':diagnostics,
            'message':'Web pages are unverified leads; check the exact product and label.'}
