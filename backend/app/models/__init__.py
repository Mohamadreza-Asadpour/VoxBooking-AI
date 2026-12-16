"""All SQLAlchemy models are imported here so ``Base.metadata`` is complete."""

from app.models.business import (
    DEFAULT_OPENING_HOURS_TEMPLATE,
    Business,
    BusinessSettings,
    User,
)
from app.models.conversation import (
    Conversation,
    ConversationMessage,
    ConversationOutcome,
    ConversationStatus,
    VoiceSession,
)
from app.models.customer import Customer, CustomerNote
from app.models.integration import ActivityLog, Integration
from app.models.providers import AIProviderConfiguration, ProviderHealth, ProviderSlot
from app.models.reservation import Reservation, ReservationHistoryEntry, ReservationSource, ReservationStatus
from app.models.support import (
    MessageAuthor,
    SupportMessage,
    SupportTicket,
    TicketCategory,
    TicketPriority,
    TicketStatus,
)
from app.models.system import AuditLog, SystemSetting

__all__ = [
    "DEFAULT_OPENING_HOURS_TEMPLATE",
    "AIProviderConfiguration",
    "ActivityLog",
    "AuditLog",
    "Business",
    "BusinessSettings",
    "Conversation",
    "ConversationMessage",
    "ConversationOutcome",
    "ConversationStatus",
    "Customer",
    "CustomerNote",
    "Integration",
    "MessageAuthor",
    "ProviderHealth",
    "ProviderSlot",
    "Reservation",
    "ReservationHistoryEntry",
    "ReservationSource",
    "ReservationStatus",
    "SupportMessage",
    "SupportTicket",
    "SystemSetting",
    "TicketCategory",
    "TicketPriority",
    "TicketStatus",
    "User",
    "VoiceSession",
]
