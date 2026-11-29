"""Setup flow for the RiPlay provider."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from music_assistant_models.config_entries import ConfigEntry
from music_assistant_models.enums import ConfigEntryType

from music_assistant.models.setup_flow import SetupFlowError
from music_assistant.providers.riplay.const import (
    CONF_API_TOKEN,
    CONF_BRIDGE_HOST,
    CONF_BRIDGE_PORT,
    DEFAULT_BRIDGE_PORT,
)

if TYPE_CHECKING:
    from music_assistant.models.setup_flow import SetupSession

_ENTRIES = (
    ConfigEntry(
        key=CONF_BRIDGE_HOST,
        type=ConfigEntryType.STRING,
        required=True,
    ),
    ConfigEntry(
        key=CONF_BRIDGE_PORT,
        type=ConfigEntryType.INTEGER,
        required=False,
        default_value=DEFAULT_BRIDGE_PORT,
    ),
    ConfigEntry(
        key=CONF_API_TOKEN,
        type=ConfigEntryType.SECURE_STRING,
        required=True,
    ),
)


async def run_setup(session: SetupSession) -> None:
    """Run the setup flow: collect the bridge details and create the provider."""
    errors: dict[str, str | SetupFlowError] | None = None
    setup_data = dict(session.context.setup_data)
    while True:
        entries = [
            replace(entry, value=setup_data.get(entry.key, entry.value)) for entry in _ENTRIES
        ]
        submitted = await session.form(entries, step_id="user", errors=errors, last_step=True)
        setup_data.update(submitted)
        try:
            # The provider reads its settings from the options (config.values), not from
            # setup_data: persist the same values in both places.
            await session.finish(setup_data, options=dict(setup_data))
            return
        except SetupFlowError as err:
            errors = {"base": err}
