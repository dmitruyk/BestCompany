"""Data models for idea requests and agent runs."""
import os
import uuid

from django.conf import settings
from django.core.validators import FileExtensionValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.ideas.soft_delete import AllObjectsManager, SoftDeleteManager, SoftDeleteModel


def idea_attachment_upload_to(instance: "IdeaAttachment", filename: str) -> str:
    ext = os.path.splitext(filename)[1].lower() or ".pdf"
    return f"idea_attachments/{instance.idea_request_id}/{uuid.uuid4()}{ext}"


class IdeaRequest(models.Model):
    """A user's business idea request that triggers the agent pipeline."""

    class Status(models.TextChoices):
        PENDING = "PENDING", _("Pending")
        RUNNING = "RUNNING", _("Running")
        SUCCEEDED = "SUCCEEDED", _("Succeeded")
        FAILED = "FAILED", _("Failed")
        CANCELLED = "CANCELLED", _("Cancelled")

    class DevelopmentStatus(models.TextChoices):
        NOT_STARTED = "NOT_STARTED", _("Not Started")
        GENERATING_FLEET = "GENERATING_FLEET", _("Generating Agent Fleet")
        READY = "READY", _("Ready")
        DEVELOPING = "DEVELOPING", _("Developing")
        COMPLETED = "COMPLETED", _("Completed")

    class Provider(models.TextChoices):
        OLLAMA = "ollama", _("Ollama (local)")
        OPENAI = "openai", _("OpenAI")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(max_length=255)
    prompt = models.TextField()
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING
    )
    provider = models.CharField(
        max_length=20, choices=Provider.choices, default=Provider.OLLAMA
    )
    model_id = models.CharField(
        max_length=100,
        blank=True,
        default="",
        help_text="Ollama model (e.g. gpt-oss:20b, qwen3) or OpenAI model; Ollama requires tool-capable model",
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="idea_requests",
    )
    accepted_at = models.DateTimeField(null=True, blank=True)
    development_status = models.CharField(
        max_length=30,
        choices=DevelopmentStatus.choices,
        default=DevelopmentStatus.NOT_STARTED,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.title} ({self.status})"


class IdeaAttachment(SoftDeleteModel):
    """PDF document attached to an idea for additional LLM context."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    idea_request = models.ForeignKey(
        IdeaRequest, on_delete=models.CASCADE, related_name="attachments"
    )
    file = models.FileField(
        upload_to=idea_attachment_upload_to,
        validators=[FileExtensionValidator(allowed_extensions=["pdf"])],
    )
    original_filename = models.CharField(max_length=255)
    extracted_text = models.TextField(
        blank=True,
        default="",
        help_text="Plain text extracted from the PDF for agent context",
    )
    file_size = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = SoftDeleteManager()
    all_objects = AllObjectsManager()

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return self.original_filename


class AgentRun(models.Model):
    """Records a single agent execution within the pipeline."""

    class Role(models.TextChoices):
        ORCHESTRATOR = "orchestrator", _("Orchestrator")
        INTERNET_EXPLORER = "internet_explorer", _("Internet Explorer")
        IDEA_GENERATOR = "idea_generator", _("Idea Generator")
        ESTIMATOR = "estimator", _("Estimator")
        EXECUTOR = "executor", _("Executor")
        CRITIC = "critic", _("Critic")
        OVERVIEWER = "overviewer", _("Overviewer")
        EVALUATOR = "evaluator", _("Evaluator")
        PROMPT_GENERATOR = "prompt_generator", _("Prompt Generator")

    class RunStatus(models.TextChoices):
        SUCCEEDED = "SUCCEEDED", _("Succeeded")
        FAILED = "FAILED", _("Failed")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    idea_request = models.ForeignKey(
        IdeaRequest, on_delete=models.CASCADE, related_name="agent_runs"
    )
    agent_name = models.CharField(max_length=100)
    role = models.CharField(max_length=50, choices=Role.choices)
    confidence = models.FloatField(null=True, blank=True)
    cycles = models.IntegerField(default=0)
    duration_ms = models.IntegerField(null=True, blank=True)
    input_tokens = models.IntegerField(null=True, blank=True)
    output_tokens = models.IntegerField(null=True, blank=True)
    total_tokens = models.IntegerField(null=True, blank=True)
    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=20, choices=RunStatus.choices, default=RunStatus.SUCCEEDED
    )
    error = models.TextField(null=True, blank=True)
    output_json = models.TextField(null=True, blank=True)

    class Meta:
        ordering = ["started_at"]

    def __str__(self) -> str:
        return f"{self.agent_name} for {self.idea_request_id}"


class AgentMessage(models.Model):
    """Individual message within an agent run (for traceability)."""

    class Kind(models.TextChoices):
        SYSTEM = "SYSTEM", _("System")
        USER = "USER", _("User")
        ASSISTANT = "ASSISTANT", _("Assistant")
        TOOL_RESULT = "TOOL_RESULT", _("Tool Result")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    agent_run = models.ForeignKey(
        AgentRun, on_delete=models.CASCADE, related_name="messages"
    )
    sequence = models.IntegerField(default=0)
    kind = models.CharField(max_length=20, choices=Kind.choices)
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["sequence"]

    def __str__(self) -> str:
        return f"{self.agent_run.agent_name} #{self.sequence} ({self.kind})"


class IdeaConclusion(models.Model):
    """Final conclusion saved from a completed idea request."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    idea_request = models.OneToOneField(
        IdeaRequest, on_delete=models.CASCADE, related_name="conclusion"
    )
    final_summary = models.TextField()
    result_json = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Conclusion for {self.idea_request.title}"


class Company(models.Model):
    """Company created when user accepts an idea and starts development."""

    class Status(models.TextChoices):
        INITIALIZING = "INITIALIZING", _("Initializing")
        ACTIVE = "ACTIVE", _("Active")
        REGENERATING_AGENTS = "REGENERATING_AGENTS", _("Regenerating Agents")
        COMPLETED = "COMPLETED", _("Completed")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    idea_request = models.OneToOneField(
        IdeaRequest, on_delete=models.CASCADE, related_name="company"
    )
    name = models.CharField(max_length=255)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="companies",
    )
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.INITIALIZING
    )
    autonomous_mode = models.BooleanField(
        default=True,
        help_text="When True, agents select plans, schedule, execute, and improve without user action",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "Companies"

    def __str__(self) -> str:
        return f"{self.name} ({self.status})"


class CompanyAgent(models.Model):
    """Persistent agent in a company fleet - CPA, Director, Marketer, etc."""

    class Role(models.TextChoices):
        FOUNDER = "founder", _("Founder (AI)")
        FOUNDER_ASSISTANT = "founder_assistant", _("Founder Assistant (AI)")
        DIRECTOR = "director", _("Director")
        PLANNER = "planner", _("Planner")
        QA = "qa", _("QA / Quality")
        CPA = "cpa", _("CPA (Budget & Finance)")
        MARKETER = "marketer", _("Marketer")
        DEVELOPER = "developer", _("Developer")
        PRODUCT = "product", _("Product Manager")
        OPERATIONS = "operations", _("Operations")
        SPECIALIST = "specialist", _("Specialist")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey(
        Company, on_delete=models.CASCADE, related_name="agents"
    )
    role = models.CharField(max_length=30, choices=Role.choices)
    name = models.CharField(max_length=100)
    system_prompt = models.TextField()
    config_json = models.TextField(blank=True, default="{}")
    priority = models.IntegerField(default=0, help_text="Higher = more priority (for directors)")
    is_ephemeral = models.BooleanField(
        default=False,
        help_text="True for specialists spawned for a single task consortium.",
    )
    created_for_task = models.ForeignKey(
        "CompanyTask",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="spawned_agents",
    )
    created_by_agent = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="spawned_specialists",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-priority", "name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.get_role_display()})"


class DirectorDiscussion(models.Model):
    """Discussion among directors that produces action proposals."""

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", _("Active")
        AWAITING_SELECTION = "AWAITING_SELECTION", _("Awaiting Selection")
        COMPLETED = "COMPLETED", _("Completed")
        FAILED = "FAILED", _("Failed")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey(
        Company, on_delete=models.CASCADE, related_name="discussions"
    )
    topic = models.TextField()
    status = models.CharField(
        max_length=30, choices=Status.choices, default=Status.ACTIVE
    )
    cancelled = models.BooleanField(
        default=False,
        help_text="When True, running discussion process will exit on next check",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.topic} ({self.status})"

    def try_complete_selection(self) -> bool:
        """Mark COMPLETED when owner (or agent) resolved every proposed action."""
        if self.status != self.Status.AWAITING_SELECTION:
            return False
        if self.actions.filter(status=ActionProposal.ActionStatus.PROPOSED).exists():
            return False
        self.status = self.Status.COMPLETED
        self.save(update_fields=["status", "updated_at"])
        return True


class DiscussionMessage(models.Model):
    """Message in a director discussion (from agent or user)."""

    class SenderType(models.TextChoices):
        USER = "user", _("User")
        AGENT = "agent", _("Agent")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    discussion = models.ForeignKey(
        DirectorDiscussion, on_delete=models.CASCADE, related_name="messages"
    )
    sender_type = models.CharField(max_length=10, choices=SenderType.choices)
    sender_agent = models.ForeignKey(
        CompanyAgent, on_delete=models.SET_NULL, null=True, blank=True
    )
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.sender_type} @ {self.created_at}"


class ActionProposal(models.Model):
    """Action proposed by a director for user to select."""

    class ActionStatus(models.TextChoices):
        PROPOSED = "PROPOSED", _("Proposed")
        SELECTED = "SELECTED", _("Selected")
        REJECTED = "REJECTED", _("Rejected")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    discussion = models.ForeignKey(
        DirectorDiscussion, on_delete=models.CASCADE, related_name="actions"
    )
    proposed_by = models.ForeignKey(
        CompanyAgent, on_delete=models.SET_NULL, null=True, related_name="proposed_actions"
    )
    action_type = models.CharField(max_length=100)
    description = models.TextField()
    status = models.CharField(
        max_length=20, choices=ActionStatus.choices, default=ActionStatus.PROPOSED
    )
    rationale = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.action_type} ({self.status})"

    def owner_can_select(self) -> bool:
        """Owner may approve a proposed action or undo a rejection."""
        return self.status in (
            self.ActionStatus.PROPOSED,
            self.ActionStatus.REJECTED,
        )

    def owner_can_reject(self) -> bool:
        """Owner may reject proposed or selected actions (not after calendar done)."""
        if self.status == self.ActionStatus.PROPOSED:
            return True
        if self.status == self.ActionStatus.SELECTED:
            return not self.calendar_entries.filter(
                status=CompanyCalendarAction.ActionStatus.DONE,
            ).exists()
        return False

    def is_scheduled(self) -> bool:
        return self.calendar_entries.exists()

    def reject_by_owner(self) -> None:
        """Reject and remove any linked calendar entries (unless already done)."""
        if not self.owner_can_reject():
            raise ValueError("This action cannot be rejected.")
        from apps.core.google_calendar import delete_google_calendar_event

        for entry in list(self.calendar_entries.all()):
            delete_google_calendar_event(entry)
            entry.delete()
        self.status = self.ActionStatus.REJECTED
        self.save(update_fields=["status"])


class UserAgentMessage(models.Model):
    """Chat message between user (owner) and a company agent."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="agent_messages"
    )
    agent = models.ForeignKey(
        CompanyAgent, on_delete=models.CASCADE, related_name="user_messages"
    )
    user_content = models.TextField()
    agent_response = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"User -> {self.agent.name} @ {self.created_at}"


class AgentPanelDiscussion(models.Model):
    """Multi-agent panel where selected fleet agents discuss an owner question."""

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", _("Active")
        COMPLETED = "COMPLETED", _("Completed")
        FAILED = "FAILED", _("Failed")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey(
        Company, on_delete=models.CASCADE, related_name="agent_panel_discussions"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="agent_panel_discussions",
    )
    question = models.TextField()
    synthesis = models.TextField(blank=True, default="")
    status = models.CharField(
        max_length=30, choices=Status.choices, default=Status.ACTIVE
    )
    cancelled = models.BooleanField(
        default=False,
        help_text="When True, running panel process will exit on next check",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        preview = (self.question[:60] + "…") if len(self.question) > 60 else self.question
        return f"{preview} ({self.status})"


class AgentPanelParticipant(models.Model):
    """Agent invited to a panel discussion, with turn order."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    discussion = models.ForeignKey(
        AgentPanelDiscussion, on_delete=models.CASCADE, related_name="participants"
    )
    agent = models.ForeignKey(
        CompanyAgent, on_delete=models.CASCADE, related_name="panel_participations"
    )
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "agent__name"]
        constraints = [
            models.UniqueConstraint(
                fields=["discussion", "agent"],
                name="unique_agent_panel_participant",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.agent.name} in panel {self.discussion_id}"


class AgentPanelMessage(models.Model):
    """Message from an agent during a panel discussion."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    discussion = models.ForeignKey(
        AgentPanelDiscussion, on_delete=models.CASCADE, related_name="messages"
    )
    agent = models.ForeignKey(
        CompanyAgent, on_delete=models.CASCADE, related_name="panel_messages"
    )
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.agent.name} @ {self.created_at}"


class CompanyAssistantConversation(models.Model):
    """A threaded assistant chat session (multiple per user per company)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey(
        Company, on_delete=models.CASCADE, related_name="assistant_conversations"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="company_assistant_conversations",
    )
    title = models.CharField(max_length=120, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        indexes = [
            models.Index(fields=["company", "user", "-updated_at"]),
        ]

    def __str__(self) -> str:
        label = self.title or f"Conversation {self.created_at:%Y-%m-%d %H:%M}"
        return f"{label} ({self.company.name})"


class CompanyAssistantMessage(models.Model):
    """Single turn in a company assistant conversation."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    conversation = models.ForeignKey(
        CompanyAssistantConversation,
        on_delete=models.CASCADE,
        related_name="messages",
    )
    company = models.ForeignKey(
        Company, on_delete=models.CASCADE, related_name="assistant_messages"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="company_assistant_messages",
    )
    user_content = models.TextField()
    assistant_response = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [
            models.Index(fields=["conversation", "created_at"]),
            models.Index(fields=["company", "user", "created_at"]),
        ]

    def __str__(self) -> str:
        return f"Assistant @ {self.company.name} ({self.created_at})"


class CompanyAssistantProposedAction(models.Model):
    """User-confirmed action suggested by the company assistant."""

    class ActionType(models.TextChoices):
        START_PLANNING_SESSION = (
            "start_planning_session",
            "Start AI planning session",
        )
        SEED_TASKS_FROM_IDEA = (
            "seed_tasks_from_idea",
            "Create tasks from idea pipeline",
        )
        DRAFT_STRATEGIC_DIRECTION = (
            "draft_strategic_direction",
            "Draft strategic direction from idea summary",
        )
        START_ANALYTICS_REPORT = (
            "start_analytics_report",
            "Start analytics report",
        )

    class Status(models.TextChoices):
        PENDING = "pending", _("Pending approval")
        RUNNING = "running", _("Running")
        COMPLETED = "completed", _("Completed")
        FAILED = "failed", _("Failed")
        REJECTED = "rejected", _("Rejected")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    message = models.ForeignKey(
        CompanyAssistantMessage,
        on_delete=models.CASCADE,
        related_name="proposed_actions",
    )
    company = models.ForeignKey(
        Company,
        on_delete=models.CASCADE,
        related_name="assistant_proposed_actions",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="assistant_proposed_actions",
    )
    action_type = models.CharField(max_length=40, choices=ActionType.choices)
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, default="")
    payload = models.JSONField(default=dict, blank=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    result_message = models.TextField(blank=True, default="")
    planning_session = models.ForeignKey(
        "PlanningSession",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assistant_proposals",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    executed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [
            models.Index(fields=["message", "status"]),
            models.Index(fields=["company", "user", "-created_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.title} ({self.get_status_display()})"


class CompanyCalendarAction(models.Model):
    """Action scheduled or completed for a specific date in the company calendar."""

    class ActionStatus(models.TextChoices):
        PLANNED = "PLANNED", _("Planned")
        IN_PROGRESS = "IN_PROGRESS", _("In Progress")
        DONE = "DONE", _("Done")
        DEFERRED = "DEFERRED", _("Deferred")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey(
        Company, on_delete=models.CASCADE, related_name="calendar_actions"
    )
    action_proposal = models.ForeignKey(
        ActionProposal,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="calendar_entries",
    )
    action_date = models.DateField(db_index=True)
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    status = models.CharField(
        max_length=20, choices=ActionStatus.choices, default=ActionStatus.PLANNED
    )
    completion_notes = models.TextField(blank=True)
    google_event_id = models.CharField(
        max_length=255,
        blank=True,
        default="",
        help_text="Google Calendar event ID when synced for the company owner.",
    )
    google_calendar_synced_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["action_date", "title"]

    def __str__(self) -> str:
        return f"{self.title} ({self.action_date})"


class CompanyTeamMember(models.Model):
    """Human participant in company development (founders, assistants, QA, etc.)."""

    class Role(models.TextChoices):
        FOUNDER = "founder", _("Founder")
        FOUNDER_ASSISTANT = "founder_assistant", _("Founder Assistant")
        DIRECTOR = "director", _("Director (Human)")
        PLANNER = "planner", _("Planner")
        QA = "qa", _("QA")
        ACCOUNTANT = "accountant", _("Accountant")
        MARKETING = "marketing", _("Marketing")
        OPERATIONS = "operations", _("Operations")
        OTHER = "other", _("Other")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey(
        Company, on_delete=models.CASCADE, related_name="team_members"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="team_memberships",
        help_text="Login account linked to this human; grants company access and task assignment.",
    )
    name = models.CharField(max_length=120)
    email = models.EmailField(blank=True, default="")
    role = models.CharField(max_length=30, choices=Role.choices)
    is_active = models.BooleanField(default=True)
    notes = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["role", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "user"],
                condition=models.Q(user__isnull=False),
                name="unique_company_user_team_member",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.get_role_display()})"


class CompanyStrategicDirection(models.Model):
    """Company development direction — agreed or verified with founders."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey(
        Company, on_delete=models.CASCADE, related_name="strategic_directions"
    )
    statement = models.TextField(
        help_text="Where the company is heading; used in weekly planning.",
    )
    founder_verified = models.BooleanField(
        default=False,
        help_text="True when founders have agreed or clarified this direction.",
    )
    verified_at = models.DateTimeField(null=True, blank=True)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="verified_directions",
    )
    is_active = models.BooleanField(
        default=True,
        help_text="Only one direction should be active per company.",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        preview = (self.statement[:60] + "…") if len(self.statement) > 60 else self.statement
        return f"{preview} ({'verified' if self.founder_verified else 'draft'})"


class PlanningSession(models.Model):
    """Weekly (Monday) or on-demand planning that produces a task scope."""

    class Trigger(models.TextChoices):
        WEEKLY = "weekly", _("Weekly (Monday)")
        MANUAL = "manual", _("User Request")

    class Status(models.TextChoices):
        DRAFT = "DRAFT", _("Draft")
        IN_PROGRESS = "IN_PROGRESS", _("In Progress")
        COMPLETED = "COMPLETED", _("Completed")
        FAILED = "FAILED", _("Failed")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey(
        Company, on_delete=models.CASCADE, related_name="planning_sessions"
    )
    trigger = models.CharField(max_length=20, choices=Trigger.choices)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.DRAFT
    )
    week_start = models.DateField(
        null=True,
        blank=True,
        help_text="Monday of the planning week, when applicable.",
    )
    summary = models.TextField(
        blank=True,
        default="",
        help_text="Outcome summary for directors/managers.",
    )
    context_snapshot = models.TextField(
        blank=True,
        default="",
        help_text="High-level context fed into planning (task results, direction).",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="planning_sessions",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Planning {self.week_start or self.created_at.date()} ({self.get_status_display()})"


class CompanyTask(SoftDeleteModel):
    """Assignable work item from planning — agent or human."""

    class Status(models.TextChoices):
        TODO = "TODO", _("To Do")
        IN_PROGRESS = "IN_PROGRESS", _("In Progress")
        BLOCKED = "BLOCKED", _("Blocked")
        DONE = "DONE", _("Done")
        CANCELLED = "CANCELLED", _("Cancelled")

    class AssigneeType(models.TextChoices):
        UNASSIGNED = "unassigned", _("Unassigned")
        AGENT = "agent", _("AI Agent")
        HUMAN = "human", _("Human")

    class ExecutionMode(models.TextChoices):
        STANDARD = "standard", _("Standard")
        WEB_RESEARCH = "web_research", _("Web research")
        RESEARCH_SYNTHESIS = "research_synthesis", _("Research synthesis")
        ANALYTICS_REPORT = "analytics_report", _("Analytics report")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey(
        Company, on_delete=models.CASCADE, related_name="tasks"
    )
    planning_session = models.ForeignKey(
        PlanningSession,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="tasks",
    )
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True, default="")
    execution_mode = models.CharField(
        max_length=30,
        choices=ExecutionMode.choices,
        default=ExecutionMode.STANDARD,
        help_text="web_research runs internet search; research_synthesis merges a group.",
    )
    investigation_group_id = models.UUIDField(
        null=True,
        blank=True,
        db_index=True,
        help_text="Links parallel research tasks and their synthesis task.",
    )
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.TODO
    )
    progress_percent = models.PositiveSmallIntegerField(
        default=0,
        help_text="0–100 completion estimate.",
    )
    assignee_type = models.CharField(
        max_length=20,
        choices=AssigneeType.choices,
        default=AssigneeType.UNASSIGNED,
    )
    assigned_agent = models.ForeignKey(
        CompanyAgent,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_tasks",
    )
    assigned_human = models.ForeignKey(
        CompanyTeamMember,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_tasks",
    )
    escalated_to_human = models.BooleanField(
        default=False,
        help_text="Agent could not complete; reassigned or needs human.",
    )
    target_date = models.DateField(null=True, blank=True)
    google_event_id = models.CharField(
        max_length=255,
        blank=True,
        default="",
        help_text="Google Calendar event ID when synced for the company owner.",
    )
    google_calendar_synced_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Last successful sync to Google Calendar.",
    )
    calendar_action = models.ForeignKey(
        CompanyCalendarAction,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="linked_tasks",
    )
    result_summary = models.TextField(
        blank=True,
        default="",
        help_text="Outcome when done; feeds next planning context.",
    )
    result_notes = models.TextField(
        blank=True,
        default="",
        help_text="Attachments, links, or extra detail for the result.",
    )
    sort_order = models.PositiveIntegerField(default=0)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = SoftDeleteManager()
    all_objects = AllObjectsManager()

    class Meta:
        ordering = ["sort_order", "created_at"]

    def __str__(self) -> str:
        return f"{self.title} ({self.get_status_display()})"

    @property
    def is_blocked_by_dependencies(self) -> bool:
        """True if any prerequisite task is not done."""
        deps = self.dependencies.select_related("depends_on").all()
        return any(
            d.depends_on.status not in (self.Status.DONE, self.Status.CANCELLED)
            for d in deps
        )


class CompanyTaskDependency(models.Model):
    """Task B depends on task A (A must complete before B can proceed)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    task = models.ForeignKey(
        CompanyTask,
        on_delete=models.CASCADE,
        related_name="dependencies",
    )
    depends_on = models.ForeignKey(
        CompanyTask,
        on_delete=models.CASCADE,
        related_name="dependents",
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["task", "depends_on"],
                name="unique_task_dependency",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.task.title} depends on {self.depends_on.title}"


class CompanyHistoryEntry(models.Model):
    """Compact audit trail for company actions and task lifecycle."""

    class EntryType(models.TextChoices):
        DIRECTION_CREATED = "direction_created", _("Direction Set")
        DIRECTION_VERIFIED = "direction_verified", _("Direction Verified")
        PLANNING_STARTED = "planning_started", _("Planning Started")
        PLANNING_COMPLETED = "planning_completed", _("Planning Completed")
        TASK_CREATED = "task_created", _("Task Created")
        TASK_UPDATED = "task_updated", _("Task Updated")
        TASK_COMPLETED = "task_completed", _("Task Completed")
        TASK_ESCALATED = "task_escalated", _("Task Escalated to Human")
        TASK_DELETED = "task_deleted", _("Task Deleted")
        TASK_RESTORED = "task_restored", _("Task Restored")
        FILE_UPLOADED = "file_uploaded", _("File Uploaded")
        FILE_DELETED = "file_deleted", _("File Deleted")
        CONSORTIUM_COMPLETED = "consortium_completed", _("Consortium Completed")
        CALENDAR_LINKED = "calendar_linked", _("Calendar Linked")
        REPORT_REQUESTED = "report_requested", _("Report Requested")
        REPORT_COMPLETED = "report_completed", _("Report Completed")
        REPORT_FAILED = "report_failed", _("Report Failed")
        REPORT_DELETED = "report_deleted", _("Report Deleted")
        REPORT_RESTORED = "report_restored", _("Report Restored")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey(
        Company, on_delete=models.CASCADE, related_name="history_entries"
    )
    entry_type = models.CharField(max_length=30, choices=EntryType.choices)
    title = models.CharField(max_length=255)
    summary = models.TextField(blank=True, default="")
    related_task = models.ForeignKey(
        CompanyTask,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="history_entries",
    )
    related_planning_session = models.ForeignKey(
        PlanningSession,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="history_entries",
    )
    metadata_json = models.TextField(blank=True, default="{}")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "Company history entries"

    def __str__(self) -> str:
        return f"{self.get_entry_type_display()}: {self.title}"


class CompanyStoredFile(SoftDeleteModel):
    """User- or agent-created file stored in S3 (or local media fallback)."""

    class Source(models.TextChoices):
        USER = "user", _("User upload")
        AGENT = "agent", _("Agent created")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey(
        Company, on_delete=models.CASCADE, related_name="stored_files"
    )
    task = models.ForeignKey(
        CompanyTask,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="stored_files",
    )
    report = models.ForeignKey(
        "CompanyAnalyticsReport",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="stored_files",
    )
    source = models.CharField(max_length=10, choices=Source.choices)
    uploaded_by_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="uploaded_company_files",
    )
    created_by_agent = models.ForeignKey(
        CompanyAgent,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_files",
    )
    original_filename = models.CharField(max_length=255)
    content_type = models.CharField(max_length=120, blank=True, default="")
    storage_key = models.CharField(
        max_length=512,
        help_text="Object key including company id and slug.",
    )
    storage_backend = models.CharField(
        max_length=20,
        default="local",
        help_text="gcs, s3, or local",
    )
    file_size = models.PositiveIntegerField(default=0)
    extracted_text = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    objects = SoftDeleteManager()
    all_objects = AllObjectsManager()

    class Meta:
        ordering = ["created_at"]
        indexes = [
            models.Index(fields=["company", "task", "created_at"]),
        ]

    def __str__(self) -> str:
        return self.original_filename


class TaskConsortium(models.Model):
    """Discussion convened by the assigned agent to solve a company task."""

    class Status(models.TextChoices):
        PLANNING = "PLANNING", _("Planning")
        ACTIVE = "ACTIVE", _("Active")
        COMPLETED = "COMPLETED", _("Completed")
        FAILED = "FAILED", _("Failed")
        SKIPPED = "SKIPPED", _("Skipped")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    task = models.ForeignKey(
        CompanyTask, on_delete=models.CASCADE, related_name="consortiums"
    )
    company = models.ForeignKey(
        Company, on_delete=models.CASCADE, related_name="task_consortiums"
    )
    lead_agent = models.ForeignKey(
        CompanyAgent,
        on_delete=models.SET_NULL,
        null=True,
        related_name="led_consortiums",
    )
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PLANNING
    )
    rationale = models.TextField(blank=True, default="")
    complexity = models.CharField(max_length=20, blank=True, default="")
    synthesis = models.TextField(blank=True, default="")
    estimated_cost_usd = models.DecimalField(
        max_digits=10, decimal_places=6, default=0
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Consortium for {self.task_id} ({self.status})"


class TaskConsortiumParticipant(models.Model):
    """Agent invited or spawned for a task consortium."""

    class Origin(models.TextChoices):
        LEAD = "lead", _("Lead")
        INVITED = "invited", _("Invited fleet agent")
        CREATED = "created", _("Created specialist")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    consortium = models.ForeignKey(
        TaskConsortium, on_delete=models.CASCADE, related_name="participants"
    )
    agent = models.ForeignKey(
        CompanyAgent,
        on_delete=models.SET_NULL,
        null=True,
        related_name="consortium_participations",
    )
    origin = models.CharField(max_length=20, choices=Origin.choices)
    sort_order = models.PositiveSmallIntegerField(default=0)
    system_prompt_snapshot = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["sort_order", "created_at"]

    def __str__(self) -> str:
        name = self.agent.name if self.agent_id else "removed agent"
        return f"{name} ({self.origin})"


class TaskConsortiumMessage(models.Model):
    """One contribution in a task consortium discussion."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    consortium = models.ForeignKey(
        TaskConsortium, on_delete=models.CASCADE, related_name="messages"
    )
    agent = models.ForeignKey(
        CompanyAgent,
        on_delete=models.SET_NULL,
        null=True,
        related_name="consortium_messages",
    )
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"Consortium message @ {self.created_at}"


class TaskAgentRun(models.Model):
    """Technical record of one LLM call made while working a company task."""

    class Purpose(models.TextChoices):
        PLAN = "plan", _("Consortium plan")
        CONTRIBUTION = "contribution", _("Consortium contribution")
        SYNTHESIS = "synthesis", _("Consortium synthesis")
        EXECUTION = "execution", _("Task execution")
        FILE = "file", _("File creation")

    class RunStatus(models.TextChoices):
        SUCCEEDED = "SUCCEEDED", _("Succeeded")
        FAILED = "FAILED", _("Failed")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    task = models.ForeignKey(
        CompanyTask, on_delete=models.CASCADE, related_name="agent_runs"
    )
    consortium = models.ForeignKey(
        TaskConsortium,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="agent_runs",
    )
    agent = models.ForeignKey(
        CompanyAgent,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="task_runs",
    )
    purpose = models.CharField(max_length=20, choices=Purpose.choices)
    provider = models.CharField(max_length=20, blank=True, default="")
    model_id = models.CharField(max_length=100, blank=True, default="")
    model_tier = models.CharField(max_length=30, blank=True, default="")
    system_prompt = models.TextField(blank=True, default="")
    user_prompt = models.TextField(blank=True, default="")
    input_tokens = models.IntegerField(null=True, blank=True)
    output_tokens = models.IntegerField(null=True, blank=True)
    total_tokens = models.IntegerField(null=True, blank=True)
    estimated_cost_usd = models.DecimalField(
        max_digits=10, decimal_places=6, default=0
    )
    duration_ms = models.IntegerField(null=True, blank=True)
    status = models.CharField(
        max_length=20, choices=RunStatus.choices, default=RunStatus.SUCCEEDED
    )
    error = models.TextField(blank=True, default="")
    output_json = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.purpose} {self.model_id} for {self.task_id}"


class CompanyAnalyticsReport(SoftDeleteModel):
    """Analytics report requested by a user or agent, with saved history."""

    class Status(models.TextChoices):
        QUEUED = "QUEUED", _("Queued")
        RESEARCHING = "RESEARCHING", _("Researching")
        WRITING = "WRITING", _("Writing")
        READY = "READY", _("Ready")
        FAILED = "FAILED", _("Failed")

    class SourceMode(models.TextChoices):
        UPLOADED = "uploaded", _("Uploaded data")
        WEB = "web", _("Internet search")
        MIXED = "mixed", _("Uploaded data and internet search")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey(
        Company, on_delete=models.CASCADE, related_name="analytics_reports"
    )
    requested_by_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="analytics_reports",
    )
    requested_by_agent = models.ForeignKey(
        CompanyAgent,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="analytics_reports",
    )
    related_task = models.ForeignKey(
        CompanyTask,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="analytics_reports",
    )
    previous_report = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reruns",
    )
    title = models.CharField(max_length=255)
    direction = models.TextField(
        help_text="Requested analysis direction or question.",
    )
    source_mode = models.CharField(
        max_length=20, choices=SourceMode.choices, default=SourceMode.MIXED
    )
    search_web = models.BooleanField(default=True)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.QUEUED
    )
    version = models.PositiveIntegerField(default=1)
    executive_summary = models.TextField(blank=True, default="")
    report_markdown = models.TextField(blank=True, default="")
    findings_json = models.TextField(blank=True, default="[]")
    sources_json = models.TextField(blank=True, default="[]")
    limitations = models.TextField(blank=True, default="")
    confidence = models.FloatField(null=True, blank=True)
    input_notes = models.TextField(blank=True, default="")
    error_message = models.TextField(blank=True, default="")
    model_id = models.CharField(max_length=100, blank=True, default="")
    estimated_cost_usd = models.DecimalField(
        max_digits=10, decimal_places=6, default=0
    )
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = SoftDeleteManager()
    all_objects = AllObjectsManager()

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["company", "status", "created_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.title} ({self.status})"
