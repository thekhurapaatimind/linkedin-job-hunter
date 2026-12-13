"""Target companies for the career-page watcher.

Source kinds and their argument (see ``jobhunter.sources``):
  greenhouse <board slug> | lever <slug> | ashby <slug> | jobvite <slug> | rippling <slug>
  workday <tenant>|<wdN>|<site> | eightfold <host>|<domain>|<location>
  atlassian | microsoft | google | deshaw   (company-specific endpoints, no argument)
"""
from jobhunter.companies.company import company

TARGETS = (
    # Highest total comp (stock included)
    company("Rubrik", ("greenhouse", "rubrik")),
    company("Stripe", ("greenhouse", "stripe")),
    company("Databricks", ("greenhouse", "databricks")),
    company("Uber", note="uber.com job-search RPC was removed (404); needs a browser check"),
    company("Atlassian", ("atlassian",)),
    company("Google", ("google",)),
    company("Microsoft", ("eightfold", "apply.careers.microsoft.com|microsoft.com|India"), ("microsoft",)),
    company("Rippling", ("rippling", "rippling"), ("ashby", "rippling")),
    company("Coinbase", ("greenhouse", "coinbase")),
    company("LinkedIn", note="careers.linkedin.com has no public JSON feed"),
    company("Confluent", ("ashby", "confluent"), note="now part of IBM; board is empty"),
    company("Snowflake", ("ashby", "snowflake"), ("greenhouse", "snowflake")),
    # Quant / trading
    company("D. E. Shaw", ("deshaw",)),
    company("Tower Research", ("greenhouse", "towerresearchcapital")),
    company("Graviton", ("greenhouse", "gravitonresearchcapital")),
    company("AlphaGrep", ("greenhouse", "alphagrepsecurities")),
    # Indian product companies
    company("Flipkart", note="TurboHire page, no feed found yet"),
    company("PhonePe", note="left Greenhouse; own page has no feed yet"),
    company("Razorpay", ("greenhouse", "razorpaysoftwareprivatelimited")),
    company("Nutanix", ("jobvite", "nutanix")),
)
