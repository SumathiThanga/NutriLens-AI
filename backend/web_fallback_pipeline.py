"""Bounded discovery from search leads, with generic public HTTPS fetching."""
import logging
from product_matching import supported_correction, host_key
from urllib.parse import urlsplit
from web_product_search import discover_web_products, source_priority
from web_content_extractor import extract_web_content, rank_product_links
from secure_web_fetch import normalize_url
from web_product_validator import validate_discovery
logger = logging.getLogger(__name__)

def run_web_fallback(product_name):
    try:
        leads = discover_web_products(product_name, limit=12)
        result = {**leads, 'search_leads': leads.get('candidates', []), 'candidates': [], 'other_results': [], 'validation_status': 'not_started'}
        correction = supported_correction(product_name, result['search_leads'])
        pages = {}; accepted = []; rejected = []; diagnostics = []; seen = set(); blocked = set()
        direct = []; roots = {}; manufacturer_roots = {}; manufacturer_leads = {}; attempts = 0
        for lead in result['search_leads'][:12]:
            try: url = normalize_url(lead['url'])
            except (ValueError, KeyError, UnicodeError): continue
            host = urlsplit(url).hostname
            root = 'https://' + host + '/'
            if lead.get('lead_type') == 'identity': continue
            roots.setdefault(host, root)
            if lead.get('lead_type') == 'manufacturer':
                manufacturer_roots.setdefault(host, root)
                manufacturer_leads.setdefault(host, lead)
                continue
            if url != root:
                ranked = rank_product_links(product_name, [{'url':url,'title':lead.get('title') or ''}], root)
                # A fuzzy search lead may fail the older exact link filter.
                if not ranked and lead.get('lead_type') == 'product':
                    ranked = [{'url':url, 'title':lead.get('title'), 'match_score':lead['match_score']}]
                direct.extend({**link, 'match_score':lead['match_score'], 'source_priority':source_priority(lead)} for link in ranked)

        def attempt(link, homepage=False):
            nonlocal attempts
            url = link['url']; host = urlsplit(url).hostname
            if url in seen or host in blocked or attempts >= 6 or len(accepted) >= 3:
                return []
            seen.add(url); attempts += 1
            page = extract_web_content(url, (correction['suggested_product'] if correction else product_name) if homepage else '')
            diagnostics.append({'url':url, **{k:page[k] for k in ('status','message','http_status','retry_after_seconds','error_origin') if k in page}})
            if page.get('http_status') in (403, 429): blocked.add(host)
            if page.get('status') != 'success': return []
            if not homepage:
                pages[url] = {'candidate':link,'content':page, 'spelling_correction':correction if correction and host_key(page.get('source_url') or url) in {host_key(u) for u in correction['evidence_sources']} else None}
                checked = validate_discovery({'status':'success','search_query':product_name,'product_pages':[pages[url]]})
                accepted.extend(checked.get('candidates', []))
                rejected.extend(checked.get('other_results', []))
            return page.get('ranked_product_links', [])

        # Reserve discovery budget for likely manufacturer roots.
        for host, root in list(manufacturer_roots.items())[:2]:
            for link in attempt({'url':root}, homepage=True)[:3]:
                attempt(link)
            if accepted: break
        # Try direct leads first, spreading the initial attempts across hosts.
        direct.sort(key=lambda x: (x['source_priority'], -x['match_score']))
        for priority in (0, 1, 2):
            first = []; rest = []; hosts = set()
            for link in direct:
                if link['source_priority'] != priority: continue
                host = urlsplit(link['url']).hostname
                (rest if host in hosts else first).append(link)
                hosts.add(host)
            for link in first + rest:
                attempt(link)
        # Homepage discovery remains useful for brand-only search leads.
        for host, root in list(roots.items())[:2]:
            if attempts >= 6 or len(accepted) >= 3: break
            for link in attempt({'url':root}, homepage=True):
                attempt(link)
        result['extraction_diagnostics']=diagnostics
        if not pages:
            result['validation_status']='no_extractable_pages'
            result['reason']='rate_limited' if any(d.get('http_status') == 429 for d in diagnostics) else 'no_extractable_pages'
            return result
        result.update(candidates=accepted, other_results=rejected, validation_status='success' if accepted or any(r.get('match_status') != 'unavailable' for r in rejected) else 'unavailable', reason='candidates_found' if accepted else 'no_validated_candidates')
        result['candidates'].sort(key=lambda c:len(c.get('facts',[])),reverse=True)
        return result
    except Exception:
        logger.exception('Web fallback failed')
        return {'status':'unavailable','validation_status':'unavailable','candidates':[],'search_leads':[],'other_results':[]}
