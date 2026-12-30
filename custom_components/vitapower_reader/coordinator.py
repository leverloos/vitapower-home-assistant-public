"""Modbus coordinator for AlphaESS VitaPower."""

from datetime import timedelta
import logging
import asyncio
from math import isfinite
from homeassistant.util import dt as dt_util

from pymodbus.client import AsyncModbusTcpClient

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    UpdateFailed,
)

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

# Alleen uitleesbare registers.
# Elk blok bevat: startadres en aantal registers.
READ_BLOCKS = (
    (0x0100, 46),  # Batterij en BMS
    (0x0131, 24),  # Batterijfouten en waarschuwingen
    (0x0400, 29),  # Omvormer, net en backup
    (0x0435, 9),   # Omvormerdiagnose, zonder PV
    (0x0440, 11),  # Omvormermodus en aanvullende gegevens
    (0x074B, 4),   # EMS- en protocolversie
)


class VitaPowerCoordinator(DataUpdateCoordinator):
    """Manage Modbus communication with the AlphaESS battery."""

    def __init__(
        self,
        hass: HomeAssistant,
        host: str,
        port: int,
        slave_id: int,
        scan_interval: int,
    ) -> None:
        """Initialize the coordinator."""

        self._bus_lock = asyncio.Lock()
        self._closed = False
        self.last_command = None
        self.last_error = None
        self.host = host
        self.port = port
        self.slave_id = slave_id

        self.client = AsyncModbusTcpClient(
            host=host,
            port=port,
            timeout=5,
        )

        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=scan_interval),
        )

    async def _ensure_connected(self) -> None:
        """Make sure the Modbus connection is available."""

        if self._closed:
            raise UpdateFailed("Reader is afgesloten")
        if not self.client.connected:
            connected = await self.client.connect()

            if not connected:
                raise UpdateFailed(
                    f"Cannot connect to AlphaESS at {self.host}:{self.port}"
                )

    async def _read_registers(
        self,
        address: int,
        count: int,
    ) -> list[int]:
        """Read a block of holding registers."""

        response = await self.client.read_holding_registers(
            address=address,
            count=count,
            device_id=self.slave_id,
        )

        if response.isError():
            raise UpdateFailed(
                f"Modbus read error at 0x{address:04X}: {response}"
            )

        if len(response.registers) != count:
            raise UpdateFailed(
                f"Unexpected register count at 0x{address:04X}"
            )

        return response.registers

    async def _async_update_data(self) -> dict:
        async with self._bus_lock:
            return await self._poll_locked()

    async def _poll_locked(self):

        try:
            await self._ensure_connected()

            data = {}

            for start_address, count in READ_BLOCKS:
                values = await self._read_registers(
                    start_address,
                    count,
                )

                for offset, value in enumerate(values):
                    data[start_address + offset] = value

            return data

        except Exception as err:
            self.client.close()

            if isinstance(err, UpdateFailed):
                raise

            raise UpdateFailed(
                f"Error reading AlphaESS Modbus data: {err}"
            ) from err

    async def async_set_power(self, power_w: int, duration_seconds: int) -> None:
        async with self._bus_lock:
            try:
                await self._ensure_connected()
                limits = control_limits(self.hass) if power_w else None
                if power_w:
                    validate_command(self.hass, limits, power_w)
                values = dispatch_frame(power_w, duration_seconds, limits)
                await self._write_locked(0x0880, values)
                self.last_command = (dt_util.utcnow(), power_w, duration_seconds)
                self.last_error = None
            except Exception as err:
                self.last_error = (dt_util.utcnow(), str(err)[:160])
                raise

    async def _write_locked(self, address, values):
        response = await self.client.write_registers(
            address=address,
            values=values,
            device_id=self.slave_id,
        )

        if response.isError():
            raise RuntimeError(
                f"Modbus write error at 0x{address:04X}: {response}"
            )

    async def async_shutdown(self) -> None:
        async with self._bus_lock:
            self._closed = True
            self.client.close()


def control_limits(hass):
    def setting(key):
        value = hass.states.get("input_select.vitapower_" + key)
        if value is None or not value.state.isdigit():
            raise ValueError("Instelling ontbreekt: " + key)
        return int(value.state)
    lo, hi = setting("soc_min"), setting("soc_max")
    charge, discharge, minimum = setting("laden_w"), setting("ontladen_w"), setting("minimum_w")
    if not (10 <= lo < hi <= 100 and 100 <= minimum <= min(charge, discharge)
            and max(charge, discharge) <= 2000):
        raise ValueError("Ongeldige batterijgrenzen")
    return lo, hi, charge, discharge, minimum


def validate_command(hass, limits, power):
    now = dt_util.utcnow()

    def recent(name):
        item = hass.states.get("sensor." + name)
        if item is None or not 0 <= (now - item.last_reported).total_seconds() <= 30:
            raise ValueError("Geen actuele meting: " + name)
        value = float(item.state)
        if not isfinite(value):
            raise ValueError("Ongeldige meting: " + name)
        return value

    soc = recent("batterijlading")
    bms = recent("maximaal_ontlaadvermogen_bms" if power > 0 else "maximaal_laadvermogen_bms")
    if abs(power) > bms or not (limits[0] < soc <= 100 if power > 0 else (0 <= soc < limits[1] or soc == limits[1] == 100)):
        raise ValueError("SOC- of BMS-grens bereikt")


def dispatch_frame(power, duration, limits):
    if not 1 <= duration <= 7200:
        raise ValueError("Ongeldige duur")
    target = 25  # Neutral stop remains available even without settings.
    if power:
        lo, hi, charge, discharge, minimum = limits
        if not minimum <= abs(power) <= (discharge if power > 0 else charge):
            raise ValueError("Buiten ingesteld vermogensbereik")
        # Round toward the safe side in 0.4 percent units.
        target = (lo * 5 + 1) // 2 if power > 0 else hi * 5 // 2
    return [1, 0, 32000 + power, 0, 0, 2, target, 0, duration]
