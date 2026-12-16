"""Pairing a device and choosing who it measures, as a subentry of the Local Health entry."""

from __future__ import annotations

import logging
from typing import Any

from bleak import BleakClient
from bleak.exc import BleakCharacteristicNotFoundError
from bleak_retry_connector import establish_connection
import voluptuous as vol

from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigSubentryFlow, SubentryFlowResult
from homeassistant.core import HomeAssistant
from homeassistant.helpers.selector import (
    DateSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
)
from homeassistant.util import slugify

from ..const import (
    CONF_ADDRESS,
    CONF_ALWAYS_ASK,
    CONF_AUTH_KEY,
    CONF_DEFAULT_PERSON,
    CONF_ENC_KEY,
    CONF_MODEL,
    CONF_NOTIFY,
    CONF_PEOPLE,
    CONF_PIN,
    SUBENTRY_DEVICE,
)
from . import PROFILES, profile_for_advertisement
from .profile import DeviceProfile

_LOGGER = logging.getLogger(__name__)


def _notify_selector(hass: HomeAssistant) -> SelectSelector:
    """Offer the phones running the Home Assistant app, which support action buttons, by name."""
    # The app's notify service is "mobile_app_" plus the slugified device name.
    names = {
        f"mobile_app_{slugify(entry.data.get('device_name', ''))}": entry.data.get("device_name")
        for entry in hass.config_entries.async_entries("mobile_app")
    }
    phones = sorted(
        n for n in hass.services.async_services_for_domain("notify") if n.startswith("mobile_app_")
    )
    return SelectSelector(
        SelectSelectorConfig(
            options=[SelectOptionDict(value=p, label=names.get(p) or p) for p in phones], multiple=True
        )
    )


class DeviceSubentryFlow(ConfigSubentryFlow):
    """Find a device, pair it when the model needs it, then say who it measures."""

    def __init__(self) -> None:
        self._discovered: dict[str, tuple[str, DeviceProfile]] = {}
        self._address = ""
        self._name = ""
        self._profile: DeviceProfile | None = None
        self._pairing_state: tuple[bytes, bytes] | None = None
        self._data: dict[str, Any] = {}
        # People whose body profile is still to ask, for devices that need it.
        self._bodies: list[dict[str, Any]] = []

    @property
    def _store(self):
        return self._get_entry().runtime_data.store

    def _paired(self) -> set[str]:
        return {s.unique_id for s in self._get_entry().get_subentries_of_type(SUBENTRY_DEVICE)}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Pick a device in range, or enter it by hand."""
        if user_input is not None:
            choice = user_input[CONF_ADDRESS]
            if choice == "manual_keys":
                return await self.async_step_manual_keys()
            if choice == "manual":
                return await self.async_step_manual_address()
            return await self._async_select(choice)

        for info in bluetooth.async_discovered_service_info(self.hass):
            if info.address not in self._paired() and (
                profile := profile_for_advertisement(info.name, info.service_uuids)
            ):
                self._discovered[info.address] = (f"{profile.name} ({info.address})", profile)
        options = {
            **{address: label for address, (label, _) in self._discovered.items()},
            "manual": "Enter a Bluetooth address",
            "manual_keys": "Enter extracted keys (advanced)",
        }
        return self.async_show_form(
            step_id="user", data_schema=vol.Schema({vol.Required(CONF_ADDRESS): vol.In(options)})
        )

    async def async_step_manual_address(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        if user_input is not None:
            return await self._async_select(user_input[CONF_ADDRESS].strip().upper())
        return self.async_show_form(
            step_id="manual_address", data_schema=vol.Schema({vol.Required(CONF_ADDRESS): str})
        )

    async def _async_select(self, address: str) -> SubentryFlowResult:
        if address in self._paired():
            return self.async_abort(reason="already_configured")
        self._address = address
        label, profile = self._discovered.get(address, (address, PROFILES["IRT6575"]))
        self._name, self._profile = label, profile
        if profile.pairing is not None:
            return await self.async_step_pairing_prompt()
        self._data = {CONF_ADDRESS: address, CONF_MODEL: profile.model_id}
        return await self.async_step_people()

    async def async_step_manual_keys(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Use keys extracted elsewhere instead of pairing."""
        errors: dict[str, str] = {}
        if user_input is not None:
            address = user_input[CONF_ADDRESS].strip().upper()
            auth_key = user_input[CONF_AUTH_KEY].strip().lower()
            enc_key = user_input[CONF_ENC_KEY].strip().lower()
            if len(auth_key) != 32 or len(enc_key) != 32:
                errors["base"] = "invalid_key_length"
            elif address in self._paired():
                return self.async_abort(reason="already_configured")
            else:
                self._address = address
                self._profile = PROFILES[user_input[CONF_MODEL]]
                self._data = {
                    CONF_ADDRESS: address,
                    CONF_AUTH_KEY: auth_key,
                    CONF_ENC_KEY: enc_key,
                    CONF_MODEL: self._profile.model_id,
                }
                return await self.async_step_people()
        return self.async_show_form(
            step_id="manual_keys",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_ADDRESS, default=self._address): str,
                    vol.Required(CONF_AUTH_KEY): str,
                    vol.Required(CONF_ENC_KEY): str,
                    vol.Required(CONF_MODEL, default="IRT6575"): vol.In(
                        {p.model_id: p.name for p in PROFILES.values() if p.pairing}
                    ),
                }
            ),
            errors=errors,
        )

    async def async_step_pairing_prompt(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Explain how to put the device in pairing mode, then ask it for a PIN."""
        if user_input is not None:
            return await self._async_request_pin()
        return self._show_pairing_form()

    def _show_pairing_form(self, error: str | None = None) -> SubentryFlowResult:
        return self.async_show_form(
            step_id="pairing_prompt",
            data_schema=vol.Schema({}),
            description_placeholders={"device_name": self._name, "address": self._address},
            errors={"base": error} if error else {},
        )

    async def _async_request_pin(self) -> SubentryFlowResult:
        ble_device = bluetooth.async_ble_device_from_address(self.hass, self._address, connectable=True)
        if not ble_device:
            return self._show_pairing_form("cannot_connect")
        try:
            client = await establish_connection(
                BleakClient, ble_device, self._name, max_attempts=3, use_services_cache=False
            )
        except Exception as err:  # noqa: BLE001
            _LOGGER.error("Pairing connection failed: %s", err)
            return self._show_pairing_form("cannot_connect")
        try:
            self._pairing_state = await self._profile.pairing.request(client)
        except TimeoutError:
            return self._show_pairing_form("pairing_timeout")
        except BleakCharacteristicNotFoundError as err:
            _LOGGER.error("Incomplete services during pairing, clearing the cache: %s", err)
            try:
                await client.clear_cache()
            except Exception as clear_err:  # noqa: BLE001
                _LOGGER.debug("Could not clear the services cache: %s", clear_err)
            return self._show_pairing_form("pairing_failed")
        except Exception as err:  # noqa: BLE001
            _LOGGER.error("Error during pairing handshake: %s", err)
            return self._show_pairing_form("pairing_failed")
        finally:
            try:
                await client.disconnect()
            except Exception:  # noqa: BLE001
                pass
        return await self.async_step_enter_pin()

    async def async_step_enter_pin(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Ask for the 6-digit PIN shown on the device."""
        errors: dict[str, str] = {}
        if user_input is not None:
            pin = user_input[CONF_PIN].strip()
            if len(pin) != 6 or not pin.isdigit():
                errors["base"] = "invalid_pin"
            elif keys := self._profile.pairing.keys_from_pin(pin, *self._pairing_state):
                self._data = {CONF_ADDRESS: self._address, CONF_MODEL: self._profile.model_id, **keys}
                return await self.async_step_people()
            else:
                errors["base"] = "pin_decrypt_failed"
        return self.async_show_form(
            step_id="enter_pin", data_schema=vol.Schema({vol.Required(CONF_PIN): str}), errors=errors
        )

    # People

    async def async_step_people(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Say who the device measures; new names become Local Health people."""
        if user_input is not None:
            self._data = {**self._data, **await self._async_people_data(user_input)}
            if self._profile.user_slots:
                self._bodies = list(self._data[CONF_PEOPLE])
                return await self.async_step_body()
            return self._async_finish()
        return await self._async_show_people()

    async def async_step_people_scale(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Same as the people step, for devices that learn who their users are."""
        return await self.async_step_people(user_input)

    async def async_step_body(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Ask each person's height, birth date and sex, kept on the person."""
        if user_input is not None:
            person = self._bodies.pop(0)
            await self.hass.async_add_executor_job(
                self._store.set_body,
                person["person_id"],
                user_input["height"],
                user_input["birth_date"],
                user_input["sex"],
            )
        if not self._bodies:
            return self._async_finish()
        person_id = self._bodies[0]["person_id"]
        persons = await self.hass.async_add_executor_job(self._store.persons)
        person = next(p for p in persons if p["id"] == person_id)
        return self.async_show_form(
            step_id="body",
            data_schema=vol.Schema(
                {
                    vol.Required("height", default=person["height"] or 170): NumberSelector(
                        NumberSelectorConfig(
                            min=50, max=250, unit_of_measurement="cm", mode=NumberSelectorMode.BOX
                        )
                    ),
                    vol.Required(
                        "birth_date", description={"suggested_value": person["birth_date"]}
                    ): DateSelector(),
                    vol.Required("sex", description={"suggested_value": person["sex"]}): SelectSelector(
                        SelectSelectorConfig(options=["female", "male"], translation_key="sex")
                    ),
                }
            ),
            description_placeholders={"person": person["name"]},
        )

    def _async_finish(self) -> SubentryFlowResult:
        if self.source == "reconfigure":
            return self.async_update_and_abort(
                self._get_entry(), self._get_reconfigure_subentry(), data=self._data
            )
        return self.async_create_entry(title=self._profile.name, data=self._data, unique_id=self._address)

    async def async_step_people_with_users(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Same as the people step, for devices with their own user buttons."""
        return await self.async_step_people(user_input)

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        subentry = self._get_reconfigure_subentry()
        self._data = dict(subentry.data)
        self._address = subentry.unique_id
        self._profile = PROFILES[subentry.data[CONF_MODEL]]
        return await self._async_show_people(subentry.data)

    async def _async_show_people(self, current: Any = None) -> SubentryFlowResult:
        current = current or {}
        persons = await self.hass.async_add_executor_job(self._store.persons)
        by_ha = {p["ha_person"]: p["id"] for p in persons if p["ha_person"]}
        options = [
            SelectOptionDict(value=s.entity_id, label=s.attributes.get("friendly_name", s.entity_id))
            for s in self.hass.states.async_all("person")
        ] + [SelectOptionDict(value=p["id"], label=p["name"]) for p in persons if not p["ha_person"]]
        # Values are HA person entity ids when the person has one, store ids otherwise.
        to_value = {v: k for k, v in by_ha.items()}
        chosen = [to_value.get(p["person_id"], p["person_id"]) for p in current.get(CONF_PEOPLE, [])]
        users = self._profile.device_users

        def person_select(multiple: bool) -> SelectSelector:
            return SelectSelector(SelectSelectorConfig(options=options, multiple=multiple, custom_value=True))

        schema: dict[Any, Any] = {}
        for user in users:
            owner = next((p for p in current.get(CONF_PEOPLE, []) if p.get("device_user") == user), None)
            schema[
                vol.Optional(
                    f"user_{user}",
                    description={
                        "suggested_value": owner and to_value.get(owner["person_id"], owner["person_id"])
                    },
                )
            ] = person_select(False)
        schema[vol.Optional(CONF_PEOPLE, default=chosen)] = person_select(True)
        if users:
            schema[vol.Required(CONF_ALWAYS_ASK, default=current.get(CONF_ALWAYS_ASK, False))] = bool
        elif not self._profile.user_slots:
            default = current.get(CONF_DEFAULT_PERSON)
            schema[
                vol.Optional(
                    CONF_DEFAULT_PERSON,
                    description={"suggested_value": default and to_value.get(default, default)},
                )
            ] = person_select(False)
        schema[vol.Optional(CONF_NOTIFY, default=current.get(CONF_NOTIFY, []))] = _notify_selector(self.hass)
        step_id = "people_with_users" if users else "people_scale" if self._profile.user_slots else "people"
        return self.async_show_form(step_id=step_id, data_schema=vol.Schema(schema))

    async def _async_people_data(self, user_input: dict[str, Any]) -> dict[str, Any]:
        resolved: dict[str, str] = {}

        async def person_id(value: str) -> str:
            if value not in resolved:
                if (state := self.hass.states.get(value)) and state.domain == "person":
                    name = state.attributes.get("friendly_name", value)
                    resolved[value] = await self.hass.async_add_executor_job(
                        self._store.person_for_ha, value, name
                    )
                elif any(
                    p["id"] == value for p in await self.hass.async_add_executor_job(self._store.persons)
                ):
                    resolved[value] = value
                else:
                    resolved[value] = await self.hass.async_add_executor_job(
                        self._store.add_person, value.strip()
                    )
            return resolved[value]

        people: dict[str, dict[str, Any]] = {}
        for user in self._profile.device_users:
            if value := (user_input.get(f"user_{user}") or "").strip():
                pid = await person_id(value)
                people[pid] = {"person_id": pid, "device_user": user}
        default = None
        if value := (user_input.get(CONF_DEFAULT_PERSON) or "").strip():
            default = await person_id(value)
            people.setdefault(default, {"person_id": default})
        for value in user_input.get(CONF_PEOPLE, []):
            if value.strip():
                pid = await person_id(value.strip())
                people.setdefault(pid, {"person_id": pid})
        if slots := self._profile.user_slots:
            # A person keeps their number: the scale files its own history under it.
            before = {p["person_id"]: p.get("device_user") for p in self._data.get(CONF_PEOPLE, [])}
            taken = {before.get(pid) for pid in people} - {None}
            free = (str(n) for n in range(1, slots + 1) if str(n) not in taken)
            for pid, person in list(people.items())[:slots]:
                person["device_user"] = before.get(pid) or next(free)
        data: dict[str, Any] = {
            CONF_PEOPLE: list(people.values()),
            CONF_NOTIFY: user_input.get(CONF_NOTIFY, []),
        }
        if self._profile.device_users or self._profile.user_slots:
            data[CONF_ALWAYS_ASK] = user_input.get(CONF_ALWAYS_ASK, False)
        else:
            data[CONF_DEFAULT_PERSON] = default
        return data
