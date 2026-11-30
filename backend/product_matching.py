"""Conservative spelling tolerance for discovery, not identity verification."""
import re

def one_edit(a, b):
    if a == b or min(len(a), len(b)) < 4 or not (a.isalpha() and b.isalpha()):
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a,b)) == 1
    if len(a) > len(b): a,b = b,a
    return len(b) == len(a)+1 and any(b[:i]+b[i+1:] == a for i in range(len(b)))

def match_words(requested, available):
    requested, available = set(requested), set(available)
    exact = requested & available
    # Require independent exact evidence and allow only one unique correction.
    pairs = [(a,b) for a in requested-exact for b in available-exact if one_edit(a,b)]
    corrections = dict(pairs) if len(exact) >= 2 and len(pairs) == 1 else {}
    return exact, corrections


def host_key(url):
    from urllib.parse import urlsplit
    return (urlsplit(url).hostname or '').lower().removeprefix('www.')


def domain_matches_brand(host, brand):
    label = host.split('.')[0]
    return label == brand or any(label == brand + suffix for suffix in ('food','foods','snacks','india','official'))


def supported_correction(query, leads):
    """One leading-token correction; corroboration is not identity verification."""
    groups = {}
    for lead in leads:
        if lead.get('lead_type') not in ('manufacturer','product'): continue
        hints = lead.get('spelling_hints') or {}
        if len(hints) != 1: continue
        old,new = next(iter(hints.items()))
        if not one_edit(old,new) or not re.match(r'^'+re.escape(old)+r'\b',query,re.I): continue
        host = host_key(lead['url'])
        title = set(re.findall(r'[a-z0-9]+',lead.get('title','').lower()))
        if new not in title: continue
        groups.setdefault((old,new),{})[host] = lead
    if len(groups)!=1: return None
    (old,new), sources = next(iter(groups.items()))
    trusted = [v for h,v in sources.items() if domain_matches_brand(h,new)]
    if not trusted and len(sources)<2: return None
    # Manufacturer evidence or two distinct host leads; page evidence still required.
    source = (trusted or list(sources.values()))[0]
    return {'original':old,'suggested':new,'suggested_product':re.sub(r'^'+re.escape(old)+r'\b',new,query,count=1,flags=re.I),'evidence_source':source['url'],'evidence_sources':[v['url'] for v in sources.values()], 'status':'unverified'}


def brand_correction(query, lead, page_url):
    return supported_correction(query,[lead]) if lead.get('url') and host_key(lead['url'])==host_key(page_url) else None
