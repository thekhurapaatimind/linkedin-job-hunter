from jobhunter.pipelines.base import Pipeline, StopRun
from jobhunter.pipelines.career_watch import CareerWatchPipeline
from jobhunter.pipelines.job_hunt import JobHuntPipeline
from jobhunter.pipelines.post_hunt import PostHuntPipeline

__all__ = ["CareerWatchPipeline", "JobHuntPipeline", "Pipeline", "PostHuntPipeline", "StopRun"]
