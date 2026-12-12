"""Config flow for Local Health: a single entry, devices are subentries of it."""

from __future__ import annotations

from typing import Any

from homeassistant.components.bluetooth import BluetoothServiceInfoBleak
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, ConfigSubentryFlow
from homeassistant.core import callback

from .const import DOMAIN, SUBENTRY_DEVICE
from .devices import profile_for_advertisement
from .devices.flow import DeviceSubentryFlow


class LocalHealthConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        return {SUBENTRY_DEVICE: DeviceSubentryFlow}

    async def async_step_bluetooth(self, discovery_info: BluetoothServiceInfoBleak) -> ConfigFlowResult:
        """A supported device in range: set up Local Health, or point to the panel to add the device."""
        if not (entries := self._async_current_entries()):
            return await self.async_step_user()
        address = discovery_info.address.upper()
        await self.async_set_unique_id(address)
        if any(s.unique_id == address for s in entries[0].get_subentries_of_type(SUBENTRY_DEVICE)):
            return self.async_abort(reason="already_configured")
        profile = profile_for_advertisement(discovery_info.name, discovery_info.service_uuids)
        self.context["title_placeholders"] = {"name": profile.name if profile else discovery_info.name}
        return await self.async_step_bluetooth_confirm()

    async def async_step_bluetooth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is None:
            return self.async_show_form(
                step_id="bluetooth_confirm", description_placeholders=self.context["title_placeholders"]
            )
        return self.async_abort(
            reason="add_in_panel", description_placeholders=self.context["title_placeholders"]
        )

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is None:
            return self.async_show_form(step_id="user")
        return self.async_create_entry(title="Local Health", data={})
