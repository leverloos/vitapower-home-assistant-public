"""Measure AC energy and integrated DC energy for each charge session."""

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class Sample:
    """A Shelly input counter and signed battery-side power."""

    at: datetime
    ac_wh: float
    ac_power: float
    dc_power: float

    @property
    def charging(self) -> bool:
        return self.ac_power > 75 and self.dc_power < -50

    @property
    def idle(self) -> bool:
        return self.ac_power <= 75 and self.dc_power >= -50


class ChargeMeter:
    """Detect a charge session and remember its first and last energy readings."""

    def __init__(self) -> None:
        self.previous: Sample | None = None
        self.start: Sample | None = None
        self.end: Sample | None = None
        self.confirmed = False
        self.interrupted = False
        self.dc_wh = 0.0
        self.end_dc_wh = 0.0

    @property
    def status(self) -> str:
        if self.end is not None:
            return "Afronden"
        if self.confirmed:
            return "Laden"
        if self.start is not None:
            return "Start bevestigen"
        return "Wachten op laden"

    def update(self, sample: Sample | None) -> dict | None:
        """Return a result once the battery has been idle for a minute."""
        if sample is None:
            if self.start is not None and self.end is None:
                self.interrupted = True
            return None

        previous = self.previous
        self.previous = sample
        elapsed = (sample.at.timestamp() - previous.at.timestamp()) if previous else 0
        continuous = previous is not None and 0 < elapsed <= 15 and sample.ac_wh >= previous.ac_wh

        if self.start is None:
            if sample.idle:
                return None
            self.start = previous if continuous else sample
            self.interrupted = not continuous
            self.confirmed = sample.charging

        if self.end is not None and not sample.charging:
            if sample.idle and (sample.at.timestamp() - self.end.at.timestamp()) >= 60:
                return self._finish()
            return None

        if self.end is not None:
            self.end = None

        if continuous:
            previous_w = max(0.0, -previous.dc_power)
            sample_w = max(0.0, -sample.dc_power)
            self.dc_wh += (previous_w + sample_w) / 2 * elapsed / 3600
        else:
            self.interrupted = True

        if sample.charging:
            self.confirmed = True
        elif self.confirmed and sample.idle:
            self.end = sample
            self.end_dc_wh = self.dc_wh
        elif not self.confirmed and (sample.idle or (sample.at.timestamp() - self.start.at.timestamp()) > 20):
            self._reset_session()
        return None

    def _finish(self) -> dict:
        start = self.start
        end = self.end
        ac = end.ac_wh - start.ac_wh
        dc = self.end_dc_wh
        usable = not self.interrupted and ac > 0 and dc >= 0
        loss = ac - dc
        quality = "Geldig"
        if not usable:
            quality = "Onvolledige meting"
        elif loss < 0:
            quality = "DC hoger dan AC: controleer de meetwaarden"
        result = {
            "begin": start.at.isoformat(timespec="seconds"),
            "einde": end.at.isoformat(timespec="seconds"),
            "shelly_begin_wh": start.ac_wh,
            "shelly_einde_wh": end.ac_wh,
            "afgenomen_ac_kwh": round(ac / 1000, 4),
            "geladen_dc_kwh": round(dc / 1000, 4),
            "verlies_wh": round(loss, 1) if usable else None,
            "verlies_pct": round(loss / ac * 100, 2) if usable else None,
            "meetkwaliteit": quality,
        }
        self._reset_session()
        return result

    def _reset_session(self) -> None:
        self.start = None
        self.end = None
        self.confirmed = False
        self.interrupted = False
        self.dc_wh = 0.0
        self.end_dc_wh = 0.0
