"""Top-20 target companies for the career-page watcher (career_watch.py).

Each company lists candidate sources in priority order. The watcher uses the first one that returns jobs
and remembers it in career_state.json, so a wrong guess here costs one extra request, not a silent gap.

Source kinds (the argument is what follows the kind):
  greenhouse  <board slug>               boards-api.greenhouse.io
  lever       <company slug>             api.lever.co
  ashby       <board slug>               api.ashbyhq.com
  workday     <tenant>|<wdN>|<site>      <tenant>.<wdN>.myworkdayjobs.com
  jobvite     <slug>                     jobs.jobvite.com
  rippling    <board slug>               api.rippling.com ATS board
  eightfold   <host>|<domain>|<location> Eightfold PCS career sites (Microsoft)
  atlassian | microsoft | uber | google | deshaw    company-specific career endpoints
"""

TARGETS = [
    # Highest total comp (stock included): realistic route to the Rs 70-90 LPA band
    {"name": "Rubrik", "sources": [("greenhouse", "rubrik")]},
    {"name": "Stripe", "sources": [("greenhouse", "stripe")]},
    {"name": "Databricks", "sources": [("greenhouse", "databricks")]},
    {"name": "Uber", "sources": []},  # uber.com job-search RPC was removed (404 ERR_MISSING_HANDLER); needs a browser check
    {"name": "Atlassian", "sources": [("atlassian", "")]},
    {"name": "Google", "sources": [("google", "")]},
    {"name": "Microsoft", "sources": [("eightfold", "apply.careers.microsoft.com|microsoft.com|India"), ("microsoft", "")]},
    {"name": "Rippling", "sources": [("rippling", "rippling"), ("ashby", "rippling")]},
    {"name": "Coinbase", "sources": [("greenhouse", "coinbase")]},
    {"name": "LinkedIn", "sources": []},  # careers.linkedin.com has no public JSON feed
    {"name": "Confluent", "sources": [("ashby", "confluent")]},  # now part of IBM; board is empty, roles appear under IBM careers
    {"name": "Snowflake", "sources": [("ashby", "snowflake"), ("greenhouse", "snowflake")]},
    # Quant / trading
    {"name": "D. E. Shaw", "sources": [("deshaw", "")]},
    {"name": "Tower Research", "sources": [("greenhouse", "towerresearchcapital")]},
    {"name": "Graviton", "sources": [("greenhouse", "gravitonresearchcapital")]},
    {"name": "AlphaGrep", "sources": [("greenhouse", "alphagrepsecurities")]},
    # Indian product companies and the rest
    {"name": "Flipkart", "sources": []},  # TurboHire page flipkart.turbohire.co/careerpage/..., no feed found yet
    {"name": "PhonePe", "sources": []},  # left Greenhouse; own page phonepe.com/careers/job-openings, no feed found yet
    {"name": "Razorpay", "sources": [("greenhouse", "razorpaysoftwareprivatelimited")]},
    {"name": "Nutanix", "sources": [("jobvite", "nutanix")]},
]
