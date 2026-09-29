from sheets_sync import sync_job_to_sheet

sample_job = {
    "job_id": "99999999",
    "title": "Cloud Infrastructure Engineer (Test)",
    "company": "Oracle Cloud Infrastructure",
    "location": "Bengaluru, Karnataka, India",
    "apply_url": "https://www.linkedin.com/jobs/view/99999999"
}

sample_eval = {
    "score": 95,
    "verdict": "STRONG_MATCH",
    "matching_highlights": [
        "Deep alignment with Java 17, Dropwizard, and microservices",
        "Direct experience with OCI, Terraform, and high-availability workflows"
    ],
    "tailored_pitch_bullets": [
        "Architected Java 17 and Dropwizard REST microservices with idempotency and optimistic locking.",
        "Automated multi-region infrastructure provisioning using Terraform and OCI SDK."
    ]
}

print("Appending test job row to Google Sheets...")
sync_job_to_sheet(sample_job, sample_eval)