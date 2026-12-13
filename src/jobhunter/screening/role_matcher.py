"""Which career-page roles are worth tracking and which deserve an instant alert."""
from __future__ import annotations

import re
from dataclasses import dataclass

from jobhunter.core.models import Job

_INCLUDE = re.compile(r"\b(engineer|engineering|developer|sde|swe|mts|programmer|member of technical staff|"
                      r"member tech|member,? technical|senior member)\b", re.I)
_EXCLUDE = re.compile(
    r"\b(intern|internship|trainee|apprentice|manager|director|vp|head of|principal|staff|distinguished|fellow|"
    r"lead|sales|recruit\w*|support|qa|sdet|test|quality|solutions?|customer|field|hardware|mechanical|"
    r"electrical|embedded|firmware|asic|rtl|verification|silicon|vlsi|physical design|scientist|researcher|"
    r"designer|ux|program|account|marketing|finance|legal|analyst|consultant|technician|network)\b", re.I)
_STRETCH = re.compile(r"\b(senior|sr\.?|iii|3|l5|p5|ic4|ic5)\b", re.I)
_INDIA = re.compile(r"\b(india|bengaluru|bangalore|hyderabad|pune|gurgaon|gurugram|noida|mumbai|chennai|delhi|"
                    r"kolkata|ahmedabad|kochi|jaipur|indore|ncr)\b", re.I)
_PRIORITY_CITY = re.compile(r"\b(bengaluru|bangalore|hyderabad|pune|gurgaon|gurugram)\b", re.I)
_ALERT_CITY = re.compile(r"\b(bengaluru|bangalore|remote)\b", re.I)
_MULTI_LOCATION = re.compile(r"\b\d+ locations?\b", re.I)


@dataclass(frozen=True)
class RoleMatcher:
    all_locations: bool = False     # also match roles outside India
    alert_all_cities: bool = False  # alert for every Indian city, not only Bengaluru / remote

    @staticmethod
    def title_matches(title: str) -> bool:
        t = re.sub(r"member of technical staff", "mts", title or "", flags=re.I)
        if re.search(r"\bmember\b", t, re.I):
            # D. E. Shaw posts "Senior Member, Tech or Lead Tech": the Member grade is the one that fits
            t = re.sub(r"\b(lead|principal)\b", "", t, flags=re.I)
        return bool(_INCLUDE.search(t) or _INCLUDE.search(title or "")) and not _EXCLUDE.search(t)

    def location_matches(self, location: str) -> bool:
        return (self.all_locations or not location or bool(_INDIA.search(location))
                or bool(_MULTI_LOCATION.search(location)))

    def matches(self, job: Job) -> bool:
        return self.title_matches(job.title) and self.location_matches(job.location)

    def wants_alert(self, job: Job) -> bool:
        """Telegram alerts focus on Bengaluru and remote. Every match still goes to the tracker sheet."""
        loc = job.location
        return self.alert_all_cities or not loc or bool(_ALERT_CITY.search(loc)) or bool(_MULTI_LOCATION.search(loc))

    @staticmethod
    def is_stretch(title: str) -> bool:
        return bool(_STRETCH.search(title or ""))

    @staticmethod
    def is_priority_city(location: str) -> bool:
        return bool(_PRIORITY_CITY.search(location or ""))
