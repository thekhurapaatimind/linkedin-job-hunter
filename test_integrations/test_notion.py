from notion_sync import add_job_to_notion

sample_job = {
    "job_id": "test_12345",
    "title": "Distributed Systems Engineer (Test)",
    "company": "Cloud Corp",
    "location": "Bengaluru, India",
    "apply_url": "https://www.linkedin.com"
}

sample_eval = {
    "score": 92,
    "verdict": "STRONG_MATCH",
    "matching_highlights": [
        "Strong Java 17 and Dropwizard alignment",
        "Direct match with distributed asynchronous workflows"
    ],
    "tailored_pitch_bullets": [
        "Architected Java Dropwizard REST APIs and asynchronous state-machine workflows across distributed nodes.",
        "Resolved thundering-herd concurrency issues using optimistic concurrency control."
    ]
}

print("Testing Notion Board card creation...")
add_job_to_notion(sample_job, sample_eval)