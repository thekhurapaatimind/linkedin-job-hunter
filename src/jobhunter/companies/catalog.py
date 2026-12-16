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

# Aayushi: SDE-2 backend (Java/Go, control-plane and distributed systems), Bengaluru, about Rs 40 LPA total.
# Top 20 Tier A product companies that publish a feed. Workday arguments are tenant|wdN|site and were not
# confirmed from the build machine: check them with the "discover" run and fix any that fail.
AAYUSHI_TARGETS = (
    company("Rubrik", ("greenhouse", "rubrik")),
    company("Stripe", ("greenhouse", "stripe")),
    company("Databricks", ("greenhouse", "databricks")),
    company("Atlassian", ("atlassian",)),
    company("Google", ("google",)),
    company("Microsoft", ("eightfold", "apply.careers.microsoft.com|microsoft.com|India"), ("microsoft",)),
    company("Snowflake", ("ashby", "snowflake"), ("greenhouse", "snowflake")),
    company("Okta", ("greenhouse", "okta")),
    company("Zscaler", ("greenhouse", "zscaler")),
    company("MongoDB", ("greenhouse", "mongodb")),
    company("Twilio", ("greenhouse", "twilio")),
    company("Coinbase", ("greenhouse", "coinbase")),
    company("Rippling", ("rippling", "rippling"), ("ashby", "rippling")),
    company("Cloudflare", ("greenhouse", "cloudflare")),
    company("Nutanix", ("jobvite", "nutanix")),
    company("Razorpay", ("greenhouse", "razorpaysoftwareprivatelimited")),
    company("Adobe", ("workday", "adobe|wd5|external_experienced")),
    company("NVIDIA", ("workday", "nvidia|wd5|NVIDIAExternalCareerSite")),
    company("Salesforce", ("workday", "salesforce|wd12|External_Career_Site")),
    company("Palo Alto Networks", ("workday", "paloaltonetworks|wd1|External")),
)

TARGETS_BY_CANDIDATE = {"abhinav": TARGETS, "aayushi": AAYUSHI_TARGETS}


def targets_for(candidate: str):
    try:
        return TARGETS_BY_CANDIDATE[candidate.strip().lower()]
    except KeyError:
        raise ValueError(f"unknown CANDIDATE {candidate!r}; expected one of {sorted(TARGETS_BY_CANDIDATE)}") from None
