from __future__ import annotations

import enum
from datetime import date, datetime
from typing import Dict, List, Optional

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.db.base import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(255), unique=True)
    target_role: Mapped[str] = mapped_column(String(120))
    skill_profile_json: Mapped[Dict] = mapped_column(JSON, default=dict)
    preferences_json: Mapped[Dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class LearningPath(Base):
    __tablename__ = "learning_paths"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(200), unique=True)
    description: Mapped[str] = mapped_column(Text)
    level: Mapped[str] = mapped_column(String(50))
    estimated_hours: Mapped[int] = mapped_column(Integer)
    order_index: Mapped[int] = mapped_column(Integer)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    tags_json: Mapped[List] = mapped_column(JSON, default=list)

    lessons: Mapped[List["Lesson"]] = relationship(back_populates="learning_path", cascade="all, delete-orphan")


class Lesson(Base):
    __tablename__ = "lessons"
    __table_args__ = (
        Index("ix_lessons_slug", "slug", unique=True),
        Index("ix_lessons_path_id", "learning_path_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    learning_path_id: Mapped[int] = mapped_column(ForeignKey("learning_paths.id"))
    title: Mapped[str] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(200), unique=True)
    summary: Mapped[str] = mapped_column(Text)
    content_md: Mapped[str] = mapped_column(Text)
    prerequisites_json: Mapped[List] = mapped_column(JSON, default=list)
    estimated_minutes: Mapped[int] = mapped_column(Integer)
    order_index: Mapped[int] = mapped_column(Integer)
    tags_json: Mapped[List] = mapped_column(JSON, default=list)

    learning_path: Mapped[LearningPath] = relationship(back_populates="lessons")


class LessonCompletion(Base):
    __tablename__ = "lesson_completions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    lesson_id: Mapped[int] = mapped_column(ForeignKey("lessons.id"))
    completed_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Course(Base):
    __tablename__ = "courses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(200), unique=True)
    description: Mapped[str] = mapped_column(Text)
    difficulty: Mapped[str] = mapped_column(String(50))
    estimated_hours: Mapped[int] = mapped_column(Integer)
    milestones_json: Mapped[List] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(50), default="planned")
    track_focus: Mapped[str] = mapped_column(String(120), default="ai-engineering")


class Exercise(Base):
    __tablename__ = "exercises"
    __table_args__ = (
        Index("ix_exercises_category", "category"),
        Index("ix_exercises_slug", "slug", unique=True),
        Index("ix_exercises_is_generated", "is_generated"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(200), unique=True)
    category: Mapped[str] = mapped_column(String(120))
    difficulty: Mapped[str] = mapped_column(String(50))
    prompt_md: Mapped[str] = mapped_column(Text)
    starter_code: Mapped[str] = mapped_column(Text)
    solution_code: Mapped[str] = mapped_column(Text)
    explanation_md: Mapped[str] = mapped_column(Text)
    tags_json: Mapped[List] = mapped_column(JSON, default=list)
    is_generated: Mapped[bool] = mapped_column(Boolean, default=False)
    parent_exercise_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("exercises.id"), nullable=True
    )


class UserExerciseAttempt(Base):
    __tablename__ = "exercise_attempts"
    __table_args__ = (
        Index("ix_attempts_user_exercise", "user_id", "exercise_id"),
        Index("ix_attempts_attempted_at", "attempted_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    exercise_id: Mapped[int] = mapped_column(ForeignKey("exercises.id"))
    submitted_code: Mapped[str] = mapped_column(Text)
    notes: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(50))
    score: Mapped[float] = mapped_column(Float)
    attempted_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    ai_feedback_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("ai_feedback.id"), nullable=True
    )


class AIFeedbackFeature(str, enum.Enum):
    """Discriminator for polymorphic reference_id mapping."""
    exercise_grade = "exercise_grade"
    deep_dive = "deep_dive"
    variation = "variation"
    interview_coach = "interview_coach"


class AIFeedback(Base):
    __tablename__ = "ai_feedback"
    __table_args__ = (
        Index("ix_ai_feedback_feature_ref", "feature", "reference_id"),
        Index("ix_ai_feedback_user_created", "user_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    feature: Mapped[str] = mapped_column(String(30), nullable=False)
    reference_id: Mapped[int] = mapped_column(Integer, nullable=False)
    user_input_hash: Mapped[str] = mapped_column(Text, nullable=False)
    prompt_template: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    response_json: Mapped[Optional[Dict]] = mapped_column(JSONB, nullable=True)
    model: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    input_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    latency_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow
    )


class KnowledgeArticle(Base):
    __tablename__ = "knowledge_articles"
    __table_args__ = (
        Index("ix_knowledge_articles_slug", "slug", unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(200), unique=True)
    category: Mapped[str] = mapped_column(String(120))
    summary: Mapped[str] = mapped_column(Text)
    content_md: Mapped[str] = mapped_column(Text)
    source_links_json: Mapped[List] = mapped_column(JSON, default=list)
    tags_json: Mapped[List] = mapped_column(JSON, default=list)
    last_reviewed_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class NewsItem(Base):
    __tablename__ = "news_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_name: Mapped[str] = mapped_column(String(120))
    title: Mapped[str] = mapped_column(String(255))
    slug: Mapped[str] = mapped_column(String(255), unique=True)
    summary: Mapped[str] = mapped_column(Text)
    source_url: Mapped[str] = mapped_column(String(500), unique=True)
    category: Mapped[str] = mapped_column(String(120), default="ai-news")
    published_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    signal_score: Mapped[int] = mapped_column(Integer, default=50)
    tags_json: Mapped[List] = mapped_column(JSON, default=list)
    is_saved: Mapped[bool] = mapped_column(Boolean, default=False)
    is_seeded: Mapped[bool] = mapped_column(Boolean, default=False)
    last_synced_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(200), unique=True)
    summary: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(50))
    category: Mapped[str] = mapped_column(String(120))
    stack_json: Mapped[List] = mapped_column(JSON, default=list)
    architecture_md: Mapped[str] = mapped_column(Text)
    repo_url: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    demo_url: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    lessons_learned_md: Mapped[str] = mapped_column(Text, default="")
    portfolio_score: Mapped[int] = mapped_column(Integer, default=0)


class JobPosting(Base):
    __tablename__ = "job_postings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_name: Mapped[str] = mapped_column(String(120))
    title: Mapped[str] = mapped_column(String(255))
    slug: Mapped[str] = mapped_column(String(255), unique=True)
    company_name: Mapped[str] = mapped_column(String(200))
    location: Mapped[str] = mapped_column(String(200), default="Remote")
    employment_type: Mapped[str] = mapped_column(String(120), default="unknown")
    summary: Mapped[str] = mapped_column(Text)
    source_url: Mapped[str] = mapped_column(String(500), unique=True)
    description_md: Mapped[str] = mapped_column(Text, default="")
    published_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    tags_json: Mapped[List] = mapped_column(JSON, default=list)
    skill_gaps_json: Mapped[List] = mapped_column(JSON, default=list)
    fit_score: Mapped[int] = mapped_column(Integer, default=0)
    is_saved: Mapped[bool] = mapped_column(Boolean, default=False)
    is_seeded: Mapped[bool] = mapped_column(Boolean, default=False)
    last_synced_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class InterviewQuestion(Base):
    __tablename__ = "interview_questions"
    __table_args__ = (
        Index("ix_interview_questions_category", "category"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    category: Mapped[str] = mapped_column(String(120))
    role_type: Mapped[str] = mapped_column(String(120))
    difficulty: Mapped[str] = mapped_column(String(50))
    question_text: Mapped[str] = mapped_column(Text)
    answer_outline_md: Mapped[str] = mapped_column(Text)
    tags_json: Mapped[List] = mapped_column(JSON, default=list)


class InterviewQuestionPractice(Base):
    __tablename__ = "interview_question_practice"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    question_id: Mapped[int] = mapped_column(ForeignKey("interview_questions.id"))
    confidence_score: Mapped[int] = mapped_column(Integer, default=3)
    notes: Mapped[str] = mapped_column(Text, default="")
    practiced_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ProgressSnapshot(Base):
    __tablename__ = "progress_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    date: Mapped[date] = mapped_column(Date, default=date.today)
    learning_completion_pct: Mapped[float] = mapped_column(Float, default=0.0)
    python_practice_count: Mapped[int] = mapped_column(Integer, default=0)
    projects_completed_count: Mapped[int] = mapped_column(Integer, default=0)
    interview_readiness_score: Mapped[int] = mapped_column(Integer, default=0)
    notes: Mapped[str] = mapped_column(Text, default="")


class MemoryCard(Base):
    __tablename__ = "memory_cards"
    __table_args__ = (
        Index("ix_memory_cards_category", "category"),
        Index("ix_memory_cards_next_review", "next_review_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    front_md: Mapped[str] = mapped_column(Text, nullable=False)
    back_md: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    source_kind: Mapped[str] = mapped_column(String(50), nullable=False)  # lesson, exercise, interview, knowledge
    source_title: Mapped[str] = mapped_column(String(500), nullable=False)
    difficulty: Mapped[str] = mapped_column(String(50), default="intermediate")
    tags_json: Mapped[Optional[list]] = mapped_column(JSON, default=list)
    review_count: Mapped[int] = mapped_column(Integer, default=0)
    last_reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    confidence: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # 1-5
    next_review_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    is_seeded: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())


class PodcastEpisode(Base):
    __tablename__ = "podcast_episodes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    youtube_url: Mapped[str] = mapped_column(Text, nullable=False)
    video_title: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    digest_length_mins: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    format: Mapped[str] = mapped_column(String(20), nullable=False, default="single")
    script_zh: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    audio_path: Mapped[str] = mapped_column(Text, nullable=False)
    duration_secs: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Summary(Base):
    __tablename__ = "summaries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_type: Mapped[str] = mapped_column(String(20), nullable=False)  # text|web|youtube
    source_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    tldr: Mapped[str] = mapped_column(Text, nullable=False)
    key_points: Mapped[List] = mapped_column(JSON, default=list)
    takeaways: Mapped[List] = mapped_column(JSON, default=list)
    sections: Mapped[List] = mapped_column(JSON, default=list)  # [{"heading": str, "points": [str]}]
    output_type: Mapped[str] = mapped_column(String(20), nullable=False, default="summary")  # summary | mindmap
    mindmap_md: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    char_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ZiweiProfile(Base):
    __tablename__ = "ziwei_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # 匿名浏览器归属（无登录）。NULL = 旧数据：对所有 device 隐藏，可经口令一次性认领。
    device_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    relation: Mapped[str] = mapped_column(String(20), default="self")  # self, family, friend
    gender: Mapped[str] = mapped_column(String(10), nullable=False)  # male, female
    birth_date: Mapped[str] = mapped_column(String(10), nullable=False)  # YYYY-MM-DD（农历输入时为农历 Y-M-D）
    birth_time_index: Mapped[int] = mapped_column(Integer, nullable=False)  # 时辰 0-12（0=早子时, 12=晚子时）
    is_lunar_input: Mapped[bool] = mapped_column(Boolean, default=False)
    is_leap_month: Mapped[bool] = mapped_column(Boolean, default=False)
    chart_json: Mapped[Dict] = mapped_column(JSON, default=dict)  # 归一化 ZiweiChart（前端 iztro 排盘结果）
    persona: Mapped[str] = mapped_column(String(20), default="sage")  # sage, taoist, analyst
    portrait_json: Mapped[Dict] = mapped_column(JSON, default=dict)  # AI 蒸馏画像（Phase 4 使用）
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ZiweiConversation(Base):
    __tablename__ = "ziwei_conversations"
    __table_args__ = (Index("ix_ziwei_conv_profile", "profile_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    profile_id: Mapped[int] = mapped_column(Integer, nullable=False)  # ZiweiProfile.id
    scenario: Mapped[str] = mapped_column(String(20), default="natal")  # natal, horoscope, synastry, report
    title: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ZiweiMessage(Base):
    __tablename__ = "ziwei_messages"
    __table_args__ = (Index("ix_ziwei_msg_conv", "conversation_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    conversation_id: Mapped[int] = mapped_column(Integer, nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # user, assistant
    content: Mapped[str] = mapped_column(Text, nullable=False)
    chart_context_json: Mapped[Dict] = mapped_column(JSON, default=dict)  # 当时盘面上下文：focus宫位、流年年份等
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class QianReading(Base):
    __tablename__ = "qian_readings"
    __table_args__ = (Index("ix_qian_reading_created", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # 匿名浏览器归属（无登录）。NULL = 旧数据：对所有 device 隐藏，可经口令一次性认领。
    device_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    sign_id: Mapped[int] = mapped_column(Integer, nullable=False)
    grade: Mapped[str] = mapped_column(String(20), default="")
    response: Mapped[str] = mapped_column(Text, default="")
    context_json: Mapped[dict] = mapped_column(JSON, default=dict)  # {sign, camera_commands, segments}
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ScribeTranscript(Base):
    __tablename__ = "scribe_transcripts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    youtube_url: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    transcript: Mapped[str] = mapped_column(Text, nullable=False)
    char_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cues: Mapped[Optional[List]] = mapped_column(JSON, nullable=True)  # [{start, end, text}]; NULL for old rows
    source: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)  # captions | audio
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class VideoTranscript(Base):
    """One timed transcript per YouTube video, shared by 炼, 织 and 录 so the same
    video is fetched (or paid for) once."""
    __tablename__ = "video_transcripts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    video_id: Mapped[str] = mapped_column(String(11), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False)  # captions | audio
    cues: Mapped[List] = mapped_column(JSON, nullable=False)  # [{start, end, text}]
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class DubVideo(Base):
    __tablename__ = "dub_videos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    youtube_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    voice_id: Mapped[str] = mapped_column(Text, nullable=False)
    video_path: Mapped[str] = mapped_column(Text, nullable=False)
    duration_secs: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    # What the viewer should know about this dub: {"missing": [{"start", "reason"}], ...}
    notes: Mapped[Optional[Dict]] = mapped_column(JSON, nullable=True)
    cues: Mapped[Optional[List]] = mapped_column(JSON, nullable=True)  # Chinese subtitles: [{start, end, text}]
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ToolkitJob(Base):
    """One background run of a 造 tool. Lives outside the HTTP request, so closing
    the page, locking the phone or a deploy no longer loses the work."""
    __tablename__ = "toolkit_jobs"
    __table_args__ = (Index("ix_toolkit_jobs_tool_status", "tool", "status"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tool: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="queued", nullable=False)  # queued, running, done, failed, cancelled
    stage: Mapped[str] = mapped_column(String(30), default="", nullable=False)
    message: Mapped[str] = mapped_column(Text, default="", nullable=False)
    progress_done: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    progress_total: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    params: Mapped[Dict] = mapped_column(JSON, default=dict, nullable=False)
    timings: Mapped[Dict] = mapped_column(JSON, default=dict, nullable=False)
    result_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    detail: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # raw cause, secrets removed
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ToolkitHealth(Base):
    """Latest result of a daily self-check (see download_check.py)."""
    __tablename__ = "toolkit_health"

    name: Mapped[str] = mapped_column(String(40), primary_key=True)
    checked_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    failures: Mapped[int] = mapped_column(Integer, default=0, nullable=False)  # in a row
    reported: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)  # this breakage was mailed
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class KoreanRegion(Base):
    __tablename__ = "korean_regions"
    __table_args__ = (
        Index("ix_korean_regions_slug", "slug", unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(120), unique=True)
    title: Mapped[str] = mapped_column(String(200))
    theme: Mapped[str] = mapped_column(String(120), default="")
    order_index: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class KoreanNode(Base):
    __tablename__ = "korean_nodes"
    __table_args__ = (
        Index("ix_korean_nodes_slug", "slug", unique=True),
        Index("ix_korean_nodes_region", "region_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    region_id: Mapped[int] = mapped_column(ForeignKey("korean_regions.id"))
    slug: Mapped[str] = mapped_column(String(160), unique=True)
    kind: Mapped[str] = mapped_column(String(20))  # reading | scene | drill | boss
    title: Mapped[str] = mapped_column(String(200))
    order_index: Mapped[int] = mapped_column(Integer, default=0)
    content_json: Mapped[Dict] = mapped_column(JSON, default=dict)


class KoreanProgress(Base):
    __tablename__ = "korean_progress"
    __table_args__ = (
        Index("ix_korean_progress_user_node", "user_id", "node_id", unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    node_id: Mapped[int] = mapped_column(ForeignKey("korean_nodes.id"))
    status: Mapped[str] = mapped_column(String(20), default="locked")  # locked|unlocked|completed
    score: Mapped[float] = mapped_column(Float, default=0.0)
    stars: Mapped[int] = mapped_column(Integer, default=0)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class KoreanConversation(Base):
    __tablename__ = "korean_conversations"
    __table_args__ = (Index("ix_korean_conv_user_node", "user_id", "node_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    node_id: Mapped[int] = mapped_column(ForeignKey("korean_nodes.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class KoreanMessage(Base):
    __tablename__ = "korean_messages"
    __table_args__ = (Index("ix_korean_msg_conv", "conversation_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    conversation_id: Mapped[int] = mapped_column(Integer, nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # user | assistant
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


# ── 付费点数 (Ziwei paid credits) ────────────────────────────────────────────────
# 匿名 device_id → account；点数记在 account 的流水里，余额 = SUM(delta)。
# 见 docs/superpowers/specs/2026-07-22-ziwei-paid-credits-design.md
class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # 购买时由 Stripe 收银台带回，用于收据 + 邮箱找回；NULL = 尚未绑定邮箱的匿名账号。
    email: Mapped[str | None] = mapped_column(String(255), nullable=True, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class AccountDevice(Base):
    """一个 account 可绑多台浏览器（device_id）。首次解盘时自动建 account + 绑当前 device。"""
    __tablename__ = "account_devices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(Integer, ForeignKey("accounts.id"), nullable=False, index=True)
    device_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class CreditLedger(Base):
    """点数流水（只增不改）。余额 = SUM(delta)。delta>0 充值/赠送，delta<0 消费。"""
    __tablename__ = "credit_ledger"
    __table_args__ = (Index("ix_credit_ledger_account", "account_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(Integer, ForeignKey("accounts.id"), nullable=False)
    delta: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(40), nullable=False)  # welcome | purchase | ziwei_oracle | refund
    order_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class PaymentOrder(Base):
    __tablename__ = "payment_orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(Integer, ForeignKey("accounts.id"), nullable=False, index=True)
    pack: Mapped[str] = mapped_column(String(40), nullable=False)          # 服务端 PACKS 的 key
    credits: Mapped[int] = mapped_column(Integer, nullable=False)          # 服务端定，不信前端
    amount_cents: Mapped[int] = mapped_column(Integer, nullable=False)     # 分（CNY 分）
    currency: Mapped[str] = mapped_column(String(10), default="cny")
    stripe_session_id: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pending")     # pending | paid | failed
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class EmailCode(Base):
    """邮箱找回的一次性验证码。"""
    __tablename__ = "email_codes"
    __table_args__ = (Index("ix_email_code_email", "email"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    code: Mapped[str] = mapped_column(String(12), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    consumed: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class BillingRequest(Base):
    """Durable idempotency records; added as a new table (no existing data rewrite)."""
    __tablename__ = "billing_requests"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    account_id: Mapped[int] = mapped_column(Integer, ForeignKey("accounts.id"), nullable=False)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    response_json: Mapped[Dict] = mapped_column(JSON, default=dict)


class SentimentPoint(Base):
    """A 股情绪面板的日频时间序列（原始发布日期，未做滞后处理）。"""
    __tablename__ = "sentiment_points"

    series: Mapped[str] = mapped_column(String(40), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    value: Mapped[float] = mapped_column(Float, nullable=False)


class SentimentSnapshot(Base):
    """更新任务算好的页面数据；API 只读这一行，不在请求里做计算。"""
    __tablename__ = "sentiment_snapshots"

    key: Mapped[str] = mapped_column(String(20), primary_key=True)
    payload_json: Mapped[Dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class SentimentEvent(Base):
    """上线后实时触发的信号。历史回测的触发不写入这里，因此不会补发邮件。"""
    __tablename__ = "sentiment_events"
    __table_args__ = (Index("ux_sentiment_event", "signal_id", "day", unique=True),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    signal_id: Mapped[str] = mapped_column(String(60), nullable=False)
    day: Mapped[date] = mapped_column(Date, nullable=False)
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class SentimentSubscriber(Base):
    __tablename__ = "sentiment_subscribers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending | active | unsubscribed
    token: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    confirm_sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    confirmed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    unsubscribed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    weekly: Mapped[bool] = mapped_column(Boolean, default=True)  # 除了信号提醒，也收周报
    source: Mapped[str] = mapped_column(String(40), default="")  # 从哪个网站或推广链接来
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class SentimentVisit(Base):
    """每天每个来源的访问次数。只有计数，不存 IP、不用 cookie。"""
    __tablename__ = "sentiment_visits"

    day: Mapped[date] = mapped_column(Date, primary_key=True)
    source: Mapped[str] = mapped_column(String(40), primary_key=True)
    count: Mapped[int] = mapped_column(Integer, default=0)


class SentimentDelivery(Base):
    """一封提醒一行；唯一键保证同一事件不会对同一订阅者重复发送。"""
    __tablename__ = "sentiment_deliveries"
    __table_args__ = (Index("ux_sentiment_delivery", "event_id", "subscriber_id", unique=True),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[int] = mapped_column(Integer, ForeignKey("sentiment_events.id"), nullable=False)
    subscriber_id: Mapped[int] = mapped_column(Integer, ForeignKey("sentiment_subscribers.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending | sent | failed
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
