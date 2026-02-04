#!/usr/bin/env python3
"""
MCP Server for GoHighLevel CRM.

Provides tools to interact with GoHighLevel's API for managing conversations,
messages, tasks, and calendar events within specific locations.

Authentication: Set the GHL_API_KEY environment variable with your
GoHighLevel Private Integration Token or OAuth Access Token (Sub-Account level).
"""

import json
import os
from typing import Optional, List
from enum import Enum

import httpx
from pydantic import BaseModel, Field, ConfigDict
from mcp.server.fastmcp import FastMCP

# ---------------------------------------------------------------------------
# Server initialisation
# ---------------------------------------------------------------------------

mcp = FastMCP("gohighlevel_mcp")

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

API_BASE_URL = "https://services.leadconnectorhq.com"
API_VERSION_DEFAULT = "2021-04-15"
API_VERSION_CONTACTS = "2021-07-28"


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def _get_api_key() -> str:
    """Return the API key from the environment or raise a clear error."""
    key = os.environ.get("GHL_API_KEY", "")
    if not key:
        raise ValueError(
            "GHL_API_KEY environment variable is not set. "
            "Set it to your GoHighLevel Private Integration Token or OAuth Access Token."
        )
    return key


def _headers(version: str = API_VERSION_DEFAULT) -> dict:
    """Build common request headers."""
    return {
        "Authorization": f"Bearer {_get_api_key()}",
        "Content-Type": "application/json",
        "Accept": "application/json",
        "Version": version,
    }


async def _api_request(
    method: str,
    path: str,
    version: str = API_VERSION_DEFAULT,
    params: Optional[dict] = None,
    json_body: Optional[dict] = None,
) -> dict:
    """Execute an HTTP request against the GoHighLevel API."""
    url = f"{API_BASE_URL}{path}"
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.request(
            method,
            url,
            headers=_headers(version),
            params=params,
            json=json_body,
        )
        response.raise_for_status()
        return response.json()


def _handle_api_error(e: Exception) -> str:
    """Return a user-friendly error message."""
    if isinstance(e, ValueError):
        return f"Configuration error: {e}"
    if isinstance(e, httpx.HTTPStatusError):
        status = e.response.status_code
        try:
            body = e.response.json()
            detail = body.get("message", body.get("error", ""))
        except Exception:
            detail = e.response.text[:300]
        if status == 400:
            return f"Error 400 Bad Request: {detail}. Check the parameters you provided."
        if status == 401:
            return (
                "Error 401 Unauthorized: Invalid or expired token. "
                "Ensure GHL_API_KEY is a valid Sub-Account token."
            )
        if status == 404:
            return f"Error 404 Not Found: {detail}. Verify the ID exists."
        if status == 422:
            return f"Error 422 Unprocessable Entity: {detail}. Check required fields."
        if status == 429:
            return "Error 429 Rate Limited: Too many requests. Wait before retrying."
        return f"Error {status}: {detail}"
    if isinstance(e, httpx.TimeoutException):
        return "Error: Request timed out. Try again or check your network."
    return f"Error: {type(e).__name__}: {e}"


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class MessageType(str, Enum):
    SMS = "SMS"
    EMAIL = "Email"
    WHATSAPP = "WhatsApp"
    IG = "IG"
    FB = "FB"
    CUSTOM = "Custom"
    LIVE_CHAT = "Live_Chat"


class ConversationStatus(str, Enum):
    ALL = "all"
    READ = "read"
    UNREAD = "unread"
    STARRED = "starred"
    RECENTS = "recents"


class AppointmentStatus(str, Enum):
    NEW = "new"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"
    SHOWED = "showed"
    NOSHOW = "noshow"
    INVALID = "invalid"


# ---------------------------------------------------------------------------
# Pydantic input models
# ---------------------------------------------------------------------------

class SearchConversationsInput(BaseModel):
    """Parameters for searching conversations in a location."""
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    location_id: str = Field(
        ..., description="GoHighLevel Location ID (required)", min_length=1
    )
    contact_id: Optional[str] = Field(
        default=None, description="Filter by Contact ID"
    )
    query: Optional[str] = Field(
        default=None, description="Free-text search query"
    )
    status: Optional[ConversationStatus] = Field(
        default=None, description="Filter: all, read, unread, starred, recents"
    )
    assigned_to: Optional[str] = Field(
        default=None,
        description="User ID(s) the conversation is assigned to (comma-separated). Use 'unassigned' for unassigned.",
    )
    limit: Optional[int] = Field(
        default=20, description="Max results (default 20)", ge=1, le=100
    )
    sort: Optional[str] = Field(
        default=None, description="Sort order: 'asc' or 'desc'"
    )
    last_message_type: Optional[str] = Field(
        default=None,
        description="Filter by last message type, e.g. TYPE_SMS, TYPE_EMAIL, TYPE_WHATSAPP",
    )


class GetConversationInput(BaseModel):
    """Parameters for fetching a single conversation."""
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    conversation_id: str = Field(
        ..., description="The Conversation ID to retrieve", min_length=1
    )


class GetMessagesInput(BaseModel):
    """Parameters for fetching messages in a conversation."""
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    conversation_id: str = Field(
        ..., description="Conversation ID", min_length=1
    )
    limit: Optional[int] = Field(
        default=20, description="Number of messages to fetch (default 20)", ge=1, le=100
    )
    last_message_id: Optional[str] = Field(
        default=None, description="Message ID to paginate after"
    )
    type: Optional[str] = Field(
        default=None,
        description="Comma-separated message types to filter, e.g. TYPE_SMS,TYPE_EMAIL",
    )


class SendMessageInput(BaseModel):
    """Parameters for sending a new message."""
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    contact_id: str = Field(
        ..., description="Contact ID of the recipient", min_length=1
    )
    type: MessageType = Field(
        ..., description="Message channel: SMS, Email, WhatsApp, IG, FB, Custom, Live_Chat"
    )
    message: Optional[str] = Field(
        default=None, description="Plain text body of the message"
    )
    subject: Optional[str] = Field(
        default=None, description="Subject line (Email only)"
    )
    html: Optional[str] = Field(
        default=None, description="HTML body (Email only)"
    )
    email_from: Optional[str] = Field(
        default=None, description="Sender email address (Email only)"
    )
    email_to: Optional[str] = Field(
        default=None,
        description="Recipient email if different from contact primary email",
    )
    from_number: Optional[str] = Field(
        default=None, description="Sender phone number (SMS/WhatsApp)"
    )
    to_number: Optional[str] = Field(
        default=None, description="Recipient phone number (SMS/WhatsApp)"
    )
    attachments: Optional[List[str]] = Field(
        default=None, description="List of attachment URLs"
    )
    template_id: Optional[str] = Field(
        default=None, description="Message template ID"
    )
    scheduled_timestamp: Optional[int] = Field(
        default=None, description="UTC timestamp in seconds to schedule the message"
    )


class CreateConversationInput(BaseModel):
    """Parameters for creating a new conversation."""
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    location_id: str = Field(
        ..., description="GoHighLevel Location ID", min_length=1
    )
    contact_id: str = Field(
        ..., description="Contact ID to start a conversation with", min_length=1
    )


class GetTasksInput(BaseModel):
    """Parameters for listing tasks on a contact."""
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    contact_id: str = Field(
        ..., description="Contact ID to list tasks for", min_length=1
    )


class CreateTaskInput(BaseModel):
    """Parameters for creating a new task on a contact."""
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    contact_id: str = Field(
        ..., description="Contact ID to attach the task to", min_length=1
    )
    title: str = Field(
        ..., description="Task title", min_length=1, max_length=500
    )
    due_date: str = Field(
        ...,
        description="Due date in ISO 8601 format, e.g. 2025-03-15T10:00:00Z",
    )
    body: Optional[str] = Field(
        default=None, description="Task description / body text"
    )
    completed: bool = Field(
        default=False, description="Whether the task starts as completed"
    )
    assigned_to: Optional[str] = Field(
        default=None, description="User ID to assign the task to"
    )


class GetCalendarsInput(BaseModel):
    """Parameters for listing calendars in a location."""
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    location_id: str = Field(
        ..., description="GoHighLevel Location ID", min_length=1
    )
    group_id: Optional[str] = Field(
        default=None, description="Optional calendar Group ID filter"
    )


class GetCalendarEventsInput(BaseModel):
    """Parameters for fetching calendar events."""
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    location_id: str = Field(
        ..., description="GoHighLevel Location ID", min_length=1
    )
    start_time: str = Field(
        ...,
        description="Start of range in epoch milliseconds, e.g. 1680373800000",
    )
    end_time: str = Field(
        ...,
        description="End of range in epoch milliseconds, e.g. 1680978599999",
    )
    calendar_id: Optional[str] = Field(
        default=None, description="Filter by Calendar ID"
    )
    user_id: Optional[str] = Field(
        default=None, description="Filter by assigned User ID"
    )
    group_id: Optional[str] = Field(
        default=None, description="Filter by Group ID"
    )


class CreateAppointmentInput(BaseModel):
    """Parameters for creating a calendar appointment."""
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    calendar_id: str = Field(
        ..., description="Calendar ID to book the appointment in", min_length=1
    )
    location_id: str = Field(
        ..., description="GoHighLevel Location ID", min_length=1
    )
    contact_id: str = Field(
        ..., description="Contact ID for the appointment", min_length=1
    )
    start_time: str = Field(
        ...,
        description="Start time in ISO 8601 with timezone, e.g. 2025-06-23T09:00:00-05:00",
    )
    end_time: Optional[str] = Field(
        default=None,
        description="End time in ISO 8601 with timezone, e.g. 2025-06-23T10:00:00-05:00",
    )
    title: Optional[str] = Field(
        default=None, description="Appointment title"
    )
    description: Optional[str] = Field(
        default=None, description="Appointment description"
    )
    appointment_status: Optional[AppointmentStatus] = Field(
        default=AppointmentStatus.NEW,
        description="Status: new, confirmed, cancelled, showed, noshow, invalid",
    )
    assigned_user_id: Optional[str] = Field(
        default=None, description="User ID to assign the appointment to"
    )
    address: Optional[str] = Field(
        default=None, description="Meeting address or link (e.g. Zoom URL)"
    )
    meeting_location_type: Optional[str] = Field(
        default=None,
        description="Meeting location type: custom, zoom, gmeet, phone, address, ms_teams",
    )
    to_notify: Optional[bool] = Field(
        default=True, description="Whether to trigger automations/notifications"
    )
    ignore_free_slot_validation: Optional[bool] = Field(
        default=False,
        description="If true, skip free-slot checks when creating the appointment",
    )


# ---------------------------------------------------------------------------
# Tool implementations – Conversations
# ---------------------------------------------------------------------------

@mcp.tool(
    name="ghl_search_conversations",
    annotations={
        "title": "Search GoHighLevel Conversations",
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": True,
    },
)
async def ghl_search_conversations(params: SearchConversationsInput) -> str:
    """Search conversations in a GoHighLevel location.

    Returns conversations matching filters such as contact, status, assigned user,
    or free-text query. Requires a Location ID.

    Args:
        params: Validated search parameters including location_id (required),
            query, status, assigned_to, contact_id, limit, sort, last_message_type.

    Returns:
        JSON string with conversations array and total count, or an error message.
    """
    try:
        query_params: dict = {"locationId": params.location_id}
        if params.contact_id:
            query_params["contactId"] = params.contact_id
        if params.query:
            query_params["query"] = params.query
        if params.status:
            query_params["status"] = params.status.value
        if params.assigned_to:
            query_params["assignedTo"] = params.assigned_to
        if params.limit:
            query_params["limit"] = params.limit
        if params.sort:
            query_params["sort"] = params.sort
        if params.last_message_type:
            query_params["lastMessageType"] = params.last_message_type

        data = await _api_request("GET", "/conversations/search", params=query_params)
        return json.dumps(data, indent=2)
    except Exception as e:
        return _handle_api_error(e)


@mcp.tool(
    name="ghl_get_conversation",
    annotations={
        "title": "Get GoHighLevel Conversation",
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": True,
    },
)
async def ghl_get_conversation(params: GetConversationInput) -> str:
    """Get details of a single conversation by its ID.

    Args:
        params: Contains conversation_id.

    Returns:
        JSON string with conversation details (contactId, locationId, type,
        unreadCount, assignedTo, starred, etc.) or an error message.
    """
    try:
        data = await _api_request(
            "GET", f"/conversations/{params.conversation_id}"
        )
        return json.dumps(data, indent=2)
    except Exception as e:
        return _handle_api_error(e)


@mcp.tool(
    name="ghl_get_messages",
    annotations={
        "title": "Get Messages in a Conversation",
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": True,
    },
)
async def ghl_get_messages(params: GetMessagesInput) -> str:
    """Retrieve messages from a GoHighLevel conversation.

    Supports pagination via last_message_id and filtering by message type.

    Args:
        params: Contains conversation_id, optional limit, last_message_id, type filter.

    Returns:
        JSON with messages array, lastMessageId, and nextPage boolean, or error.
    """
    try:
        query_params: dict = {}
        if params.limit:
            query_params["limit"] = params.limit
        if params.last_message_id:
            query_params["lastMessageId"] = params.last_message_id
        if params.type:
            query_params["type"] = params.type

        data = await _api_request(
            "GET",
            f"/conversations/{params.conversation_id}/messages",
            params=query_params,
        )
        return json.dumps(data, indent=2)
    except Exception as e:
        return _handle_api_error(e)


@mcp.tool(
    name="ghl_send_message",
    annotations={
        "title": "Send a Message via GoHighLevel",
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": False,
        "openWorldHint": True,
    },
)
async def ghl_send_message(params: SendMessageInput) -> str:
    """Send a new message to a contact through GoHighLevel.

    Supports SMS, Email, WhatsApp, Instagram, Facebook, Custom, and Live Chat channels.

    Args:
        params: Contains contactId, type, message body, and channel-specific fields
            (subject/html for Email, fromNumber/toNumber for SMS, etc.).

    Returns:
        JSON with conversationId, messageId, and optional emailMessageId, or error.
    """
    try:
        body: dict = {
            "type": params.type.value,
            "contactId": params.contact_id,
        }
        if params.message is not None:
            body["message"] = params.message
        if params.subject is not None:
            body["subject"] = params.subject
        if params.html is not None:
            body["html"] = params.html
        if params.email_from is not None:
            body["emailFrom"] = params.email_from
        if params.email_to is not None:
            body["emailTo"] = params.email_to
        if params.from_number is not None:
            body["fromNumber"] = params.from_number
        if params.to_number is not None:
            body["toNumber"] = params.to_number
        if params.attachments:
            body["attachments"] = params.attachments
        if params.template_id is not None:
            body["templateId"] = params.template_id
        if params.scheduled_timestamp is not None:
            body["scheduledTimestamp"] = params.scheduled_timestamp

        data = await _api_request(
            "POST", "/conversations/messages", json_body=body
        )
        return json.dumps(data, indent=2)
    except Exception as e:
        return _handle_api_error(e)


@mcp.tool(
    name="ghl_create_conversation",
    annotations={
        "title": "Create a GoHighLevel Conversation",
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": False,
        "openWorldHint": True,
    },
)
async def ghl_create_conversation(params: CreateConversationInput) -> str:
    """Create a new conversation for a contact in a location.

    Args:
        params: Contains location_id and contact_id.

    Returns:
        JSON with the created conversation object, or error.
    """
    try:
        body = {
            "locationId": params.location_id,
            "contactId": params.contact_id,
        }
        data = await _api_request("POST", "/conversations/", json_body=body)
        return json.dumps(data, indent=2)
    except Exception as e:
        return _handle_api_error(e)


# ---------------------------------------------------------------------------
# Tool implementations – Tasks
# ---------------------------------------------------------------------------

@mcp.tool(
    name="ghl_get_tasks",
    annotations={
        "title": "Get Tasks for a Contact",
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": True,
    },
)
async def ghl_get_tasks(params: GetTasksInput) -> str:
    """List all tasks associated with a contact.

    Args:
        params: Contains contact_id.

    Returns:
        JSON with tasks array (id, title, body, dueDate, completed, assignedTo), or error.
    """
    try:
        data = await _api_request(
            "GET",
            f"/contacts/{params.contact_id}/tasks",
            version=API_VERSION_CONTACTS,
        )
        return json.dumps(data, indent=2)
    except Exception as e:
        return _handle_api_error(e)


@mcp.tool(
    name="ghl_create_task",
    annotations={
        "title": "Create a Task for a Contact",
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": False,
        "openWorldHint": True,
    },
)
async def ghl_create_task(params: CreateTaskInput) -> str:
    """Create a new task on a contact in GoHighLevel.

    Args:
        params: Contains contact_id, title, due_date (ISO 8601), and optional
            body, completed flag, assigned_to user ID.

    Returns:
        JSON with the created task object, or error.
    """
    try:
        body: dict = {
            "title": params.title,
            "dueDate": params.due_date,
            "completed": params.completed,
        }
        if params.body is not None:
            body["body"] = params.body
        if params.assigned_to is not None:
            body["assignedTo"] = params.assigned_to

        data = await _api_request(
            "POST",
            f"/contacts/{params.contact_id}/tasks",
            version=API_VERSION_CONTACTS,
            json_body=body,
        )
        return json.dumps(data, indent=2)
    except Exception as e:
        return _handle_api_error(e)


# ---------------------------------------------------------------------------
# Tool implementations – Calendars
# ---------------------------------------------------------------------------

@mcp.tool(
    name="ghl_get_calendars",
    annotations={
        "title": "List Calendars in a Location",
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": True,
    },
)
async def ghl_get_calendars(params: GetCalendarsInput) -> str:
    """Get all calendars for a GoHighLevel location.

    Args:
        params: Contains location_id and optional group_id.

    Returns:
        JSON with calendars array (id, name, calendarType, slug, slotDuration, etc.), or error.
    """
    try:
        query_params: dict = {"locationId": params.location_id}
        if params.group_id:
            query_params["groupId"] = params.group_id

        data = await _api_request("GET", "/calendars/", params=query_params)
        return json.dumps(data, indent=2)
    except Exception as e:
        return _handle_api_error(e)


@mcp.tool(
    name="ghl_get_calendar_events",
    annotations={
        "title": "Get Calendar Events",
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": True,
    },
)
async def ghl_get_calendar_events(params: GetCalendarEventsInput) -> str:
    """Fetch calendar events (appointments) within a time range for a location.

    Requires location_id, start_time, and end_time (epoch milliseconds).
    Optionally filter by calendar_id, user_id, or group_id.

    Args:
        params: Contains location_id, start_time, end_time, and optional filters.

    Returns:
        JSON with events array (id, title, startTime, endTime, appointmentStatus,
        contactId, assignedUserId, etc.), or error.
    """
    try:
        query_params: dict = {
            "locationId": params.location_id,
            "startTime": params.start_time,
            "endTime": params.end_time,
        }
        if params.calendar_id:
            query_params["calendarId"] = params.calendar_id
        if params.user_id:
            query_params["userId"] = params.user_id
        if params.group_id:
            query_params["groupId"] = params.group_id

        data = await _api_request("GET", "/calendars/events", params=query_params)
        return json.dumps(data, indent=2)
    except Exception as e:
        return _handle_api_error(e)


@mcp.tool(
    name="ghl_create_appointment",
    annotations={
        "title": "Create a Calendar Appointment",
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": False,
        "openWorldHint": True,
    },
)
async def ghl_create_appointment(params: CreateAppointmentInput) -> str:
    """Create a new appointment on a GoHighLevel calendar.

    Args:
        params: Contains calendar_id, location_id, contact_id, start_time (ISO 8601),
            and optional end_time, title, description, appointment_status,
            assigned_user_id, address, meeting_location_type, to_notify,
            ignore_free_slot_validation.

    Returns:
        JSON with the created appointment (id, calendarId, startTime, endTime,
        appointmentStatus, etc.), or error.
    """
    try:
        body: dict = {
            "calendarId": params.calendar_id,
            "locationId": params.location_id,
            "contactId": params.contact_id,
            "startTime": params.start_time,
        }
        if params.end_time is not None:
            body["endTime"] = params.end_time
        if params.title is not None:
            body["title"] = params.title
        if params.description is not None:
            body["description"] = params.description
        if params.appointment_status is not None:
            body["appointmentStatus"] = params.appointment_status.value
        if params.assigned_user_id is not None:
            body["assignedUserId"] = params.assigned_user_id
        if params.address is not None:
            body["address"] = params.address
        if params.meeting_location_type is not None:
            body["meetingLocationType"] = params.meeting_location_type
        if params.to_notify is not None:
            body["toNotify"] = params.to_notify
        if params.ignore_free_slot_validation is not None:
            body["ignoreFreeSlotValidation"] = params.ignore_free_slot_validation

        data = await _api_request(
            "POST", "/calendars/events/appointments", json_body=body
        )
        return json.dumps(data, indent=2)
    except Exception as e:
        return _handle_api_error(e)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    mcp.run()


if __name__ == "__main__":
    main()
