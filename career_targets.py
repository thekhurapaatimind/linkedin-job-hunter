"""Top-20 target companies for the career-page watcher (career_watch.py).

Each company lists candidate sources in priority order. The watcher uses the first one that returns jobs
and remembers it in career_state.json, so a wrong guess here costs one extra request, not a silent gap.

Source kinds (the argument is what follows the kind):
  greenhouse  <board slug>               boards-api.greenhouse.io
  lever       <company slug>             api.lever.co
  ashby       <board slug>               api.ashbyhq.com
  workday     <tenant>|<wdN>|<site>      <tenant>.<wdN>.myworkdayjobs.com
  atlassian | microsoft | uber | google | deshaw    company-specific career endpoints
  linkedin    <LinkedIn company id>      guest search, last resort (LinkedIn lags the company page)
  linkedin_kw <company name>             guest keyword search filtered by company name, last resort
"""

TARGETS = [
    # Highest total comp (stock included): realistic route to the Rs 70-90 LPA band
    {"name": "Rubrik", "sources": [("greenhouse", "rubrik")]},
    {"name": "Stripe", "sources": [("greenhouse", "stripe")]},
    {"name": "Databricks", "sources": [("greenhouse", "databricks")]},
    {"name": "Uber", "sources": [("uber", "")]},
    {"name": "Atlassian", "sources": [("atlassian", "")]},
    {"name": "Google", "sources": [("google", "")]},
    {"name": "Microsoft", "sources": [("microsoft", "")]},
    {"name": "Rippling", "sources": [("ashby", "rippling"), ("greenhouse", "rippling")]},
    {"name": "Coinbase", "sources": [("greenhouse", "coinbase")]},
    {"name": "LinkedIn", "sources": [("linkedin", "1337")]},
    {"name": "Confluent", "sources": [("ashby", "confluent"), ("greenhouse", "confluent"), ("lever", "confluent")]},
    {"name": "Snowflake", "sources": [("ashby", "snowflake"), ("greenhouse", "snowflake")]},
    # Quant / trading
    {"name": "D. E. Shaw", "sources": [("deshaw", "")]},
    {"name": "Tower Research", "sources": [
        ("greenhouse", "towerresearchcapital"), ("greenhouse", "tower"), ("lever", "tower-research-capital"),
        ("ashby", "tower-research-capital"), ("linkedin_kw", "Tower Research Capital")]},
    {"name": "Graviton", "sources": [
        ("lever", "gravitontrading"), ("greenhouse", "gravitontrading"), ("ashby", "graviton"),
        ("linkedin_kw", "Graviton Research Capital")]},
    {"name": "AlphaGrep", "sources": [
        ("lever", "alphagrep"), ("greenhouse", "alphagrep"), ("ashby", "alphagrep"),
        ("linkedin_kw", "AlphaGrep Securities")]},
    # Indian product companies and the rest
    {"name": "Flipkart", "sources": [("linkedin_kw", "Flipkart")]},
    {"name": "PhonePe", "sources": [("greenhouse", "phonepe"), ("lever", "phonepe"), ("linkedin_kw", "PhonePe")]},
    {"name": "Razorpay", "sources": [
        ("greenhouse", "razorpaysoftwareprivatelimited"), ("greenhouse", "razorpay"), ("lever", "razorpay"),
        ("linkedin_kw", "Razorpay")]},
    {"name": "Nutanix", "sources": [
        ("workday", "nutanix|wd1|Nutanix_Careers"), ("workday", "nutanix|wd1|Careers"), ("greenhouse", "nutanix")]},
]
