"""
DeFi Aegis v2 — Sphere API Client
Handles paginated responses from Sphere API.
"""

import requests
from config import SPHERE_API_BASE


def fetch_paginated(url, params=None, max_pages=100, page_size=500, timeout=30):
    """Fetch all pages from a paginated Sphere API endpoint.
    
    Uses limit param for larger pages (500 instead of default 20).
    Follows 'next' URL for pagination.
    """
    all_results = []
    current_url = url
    current_params = dict(params or {})
    current_params["limit"] = page_size
    page = 0

    while current_url and page < max_pages:
        try:
            resp = requests.get(current_url, 
                               params=current_params if page == 0 else None, 
                               timeout=timeout)
            resp.raise_for_status()
            data = resp.json()

            if isinstance(data, dict):
                inner = data.get("data", data)
                
                if isinstance(inner, dict) and "results" in inner:
                    results = inner["results"]
                    all_results.extend(results)
                    
                    pagination = inner.get("pagination", {})
                    next_url = pagination.get("next")
                    total = pagination.get("total", "?")
                    
                    if page == 0:
                        print(f"    (total: {total}, pages: {pagination.get('pages', '?')}, per_page: {page_size})")
                    
                    if next_url and results:
                        current_url = next_url.replace("http://", "https://")
                        page += 1
                    else:
                        break
                elif isinstance(inner, list):
                    all_results.extend(inner)
                    break
                else:
                    break
            elif isinstance(data, list):
                all_results.extend(data)
                break
            else:
                break

        except requests.RequestException as e:
            print(f"  [ERROR] API request failed (page {page}): {e}")
            break

    return all_results


def fetch_aave_users(network, params=None):
    """Fetch users with pagination. Uses 500/page to minimize API calls."""
    url = f"{SPHERE_API_BASE}/aave/{network}/users/"
    return fetch_paginated(url, params=params, max_pages=50, page_size=500, timeout=60)


def fetch_aave_markets(network):
    """Fetch markets (usually fits in one page)."""
    url = f"{SPHERE_API_BASE}/aave/{network}/markets/"
    return fetch_paginated(url, max_pages=5, page_size=500, timeout=30)
