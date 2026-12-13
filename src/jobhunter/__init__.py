"""jobhunter: finds fitting jobs early, scores them against a candidate profile and routes the good ones to you.

Three pipelines share one set of building blocks:

* ``hunt``  - LinkedIn guest job search -> screening rules -> LLM evaluation -> Telegram / Sheets / Notion
* ``posts`` - hiring-manager posts on LinkedIn -> LLM evaluation -> Telegram / Sheets
* ``watch`` - company career pages (Greenhouse, Lever, Workday, ...) -> new-role alerts -> per-company tracker
"""

__version__ = "2.0.0"
