"""CRM package: provider abstraction, internal CRM, HubSpot, sync service."""

from app.crm.base import CRMProvider, CRMResult, SyncOperation
from app.crm.internal import InternalCRMProvider
from app.crm.sync import CRMSyncService

__all__ = ["CRMProvider", "CRMResult", "CRMSyncService", "InternalCRMProvider", "SyncOperation"]
