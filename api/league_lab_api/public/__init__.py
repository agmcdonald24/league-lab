"""ISAF's public discovery layer (SEO-1): server-rendered public pages, the sitemap, robots, structured data and the
publication record that drives IndexNow. Read ``docs/SEO.md`` first.

Layout:

* ``config``    the canonical origin, the indexing switches, the IndexNow key — every environment variable in one place
* ``page``      ``Page``: one public page (canonical path, head, body, JSON-LD, freshness) and its content hash
* ``markup``    escaped HTML builders (tables, links, breadcrumbs, the source line) — the only way a family writes HTML
* ``registry``  the families of pages; ``resolve(path, params)`` and ``eligible()`` over all of them
* ``render``    a ``Page`` into the web app's shell (``index.html``): the head between the ``ll:seo`` markers and the body
                inside ``<div id="app">``, which the web app replaces when it starts
* ``routes``    ``/robots.txt``, ``/llms.txt``, the IndexNow key file, ``GET /api/public/page``, ``GET /api/public/status``
* ``spa``       the web app's own paths, so an unknown path answers 404 instead of a soft 200
* families      ``dynasty_pages``, ``prospect_pages``, ``nfl_pages``, ``research_pages``
* ``publish`` / ``indexnow``  the nightly's publication record and the IndexNow client (scripts/publish_pages.py)

Rule: a family never queries per request beyond its own cached loader, never raises into the request (``registry``
catches and logs), and never shows a value it does not have (AGENTS.md rule 5: unknown is not zero).
"""
