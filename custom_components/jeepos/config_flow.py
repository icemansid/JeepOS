"""Configure JeepOS through the Home Assistant interface."""

import voluptuous as vol

from homeassistant import config_entries

from .const import (
    DOMAIN,
    CONF_DEVICE,
    CONF_SOURCE,
    DEFAULT_DEVICE,
    DEFAULT_SOURCE,
    SUPPORTED_SOURCES,
)

from .mqtt_transport import history_topics


class JeepOSConfigFlow(
    config_entries.ConfigFlow,
    domain=DOMAIN,
):

    VERSION = 1

    async def async_step_user(self, user_input=None):

        errors = {}

        if user_input is not None:

            device = user_input[CONF_DEVICE]
            source = user_input[CONF_SOURCE]

            try:

                history_topics(device, source)

                if source not in SUPPORTED_SOURCES:
                    raise ValueError("Unsupported source")

            except ValueError:

                errors["base"] = "invalid_configuration"

            else:

                await self.async_set_unique_id(
                    f"{device}/{source}"
                )

                self._abort_if_unique_id_configured()

                return self.async_create_entry(
                    title=f"JeepOS ({device}, {source})",
                    data=user_input,
                )

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({
                vol.Required(
                    CONF_DEVICE,
                    default=DEFAULT_DEVICE,
                ): str,

                vol.Required(
                    CONF_SOURCE,
                    default=DEFAULT_SOURCE,
                ): vol.In(SUPPORTED_SOURCES),
            }),
            errors=errors,
        )
