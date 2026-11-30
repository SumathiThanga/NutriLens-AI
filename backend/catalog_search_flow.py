"""Catalog-first orchestration; broader results are candidates only."""
import logging
import requests


def search_catalog_then_web(product_name, fallback_product_name, search, web_search, register):
    primary = ' '.join(product_name.split())
    fallback = ' '.join((fallback_product_name or '').split())
    # Only allow removal of a trailing descriptor, not arbitrary query replacement.
    queries = [primary]
    if len(fallback) >= 2 and primary.casefold().startswith(fallback.casefold() + ' '):
        queries.append(fallback)
    attempts = []
    products = []
    for query in queries:
        try:
            products = search(query)
            attempts.append({'query': query, 'status': 'success', 'total_results': len(products)})
        except requests.RequestException:
            logging.exception('Catalog search failed for %r', query)
            attempts.append({'query': query, 'status': 'unavailable', 'total_results': 0})
            continue
        if products:
            break
    catalog_status = 'success' if any(a['status'] == 'success' for a in attempts) else 'unavailable'
    relaxed = bool(products and query != primary)
    web = {'status': 'not_needed', 'candidates': []}
    if not products:
        # Keep original identity constraints for website validation.
        web = web_search(primary)
        register(web)
    return {'status': 'success' if catalog_status == 'success' else 'partial_success',
            'search_query': primary, 'total_results': len(products), 'products': products,
            'catalog_status': catalog_status, 'web_discovery': web,
            'catalog_attempts': attempts, 'variant_relaxed': relaxed,
            'matched_catalog_query': query if products else None}
