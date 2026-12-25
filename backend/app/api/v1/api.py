from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.v1.routes import adaptive, ai_feedback, billing, copilot, courses, critique, dashboard, deep_dives, dub, exercise_variations, exercises, interview, interview_coaching, jobs, knowledge, korean, learning, live_jobs, memory, news, owner, podcast, projects, qian, recommendations, resume, scribe, sentiment, streaks, summary, toolkit_jobs, ziwei
from app.core.owner import require_owner, require_owner_to_change

# The 造 tools spend money on every run, so using them can be put behind a passcode.
# What they have finished stays public.
owner_only = [Depends(require_owner)]
owner_to_change = [Depends(require_owner_to_change)]

api_router = APIRouter()
api_router.include_router(owner.router)
api_router.include_router(dashboard.router)
api_router.include_router(learning.router)
api_router.include_router(courses.router)
api_router.include_router(exercises.router)
api_router.include_router(knowledge.router)
api_router.include_router(news.router)
api_router.include_router(jobs.router)
api_router.include_router(projects.router)
api_router.include_router(interview.router)
api_router.include_router(interview_coaching.router)
api_router.include_router(recommendations.router)
api_router.include_router(adaptive.router)
api_router.include_router(deep_dives.router)
api_router.include_router(exercise_variations.router)
api_router.include_router(ai_feedback.router)
api_router.include_router(copilot.router)
api_router.include_router(memory.router)
api_router.include_router(resume.router)
api_router.include_router(streaks.router)
api_router.include_router(live_jobs.router)
api_router.include_router(podcast.router, dependencies=owner_to_change)
api_router.include_router(dub.router, dependencies=owner_to_change)
api_router.include_router(toolkit_jobs.router, dependencies=owner_only)
api_router.include_router(summary.router, dependencies=owner_to_change)
api_router.include_router(scribe.router, dependencies=owner_to_change)
api_router.include_router(ziwei.router)
api_router.include_router(qian.router)
api_router.include_router(korean.router)
api_router.include_router(critique.router)
api_router.include_router(billing.router)
api_router.include_router(sentiment.router)
