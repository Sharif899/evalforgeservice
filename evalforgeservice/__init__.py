"""evalforgeservice: a live LLM evaluation and red teaming platform.

Core ideas, kept from evalforge and extended for a public service:
* tasks are versioned data, not code
* every model answer is scored twice: once by a deterministic rubric
  (key point coverage) and once by an LLM judge
* every run is stored with a full audit log
* release gates turn the numbers into a pass or fail verdict
* models under test are BYOK, so a stranger can never drain Sherif's
  free quota; the judge runs on Sherif's keys behind a daily cap
"""

__version__ = "0.1.0"
