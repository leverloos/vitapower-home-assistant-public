"""Read-only checks of the session meter using simulated samples."""

from datetime import datetime, timedelta, timezone

from .measurement import ChargeMeter, Sample


def run_checks():
    """Return the results without reading or controlling live devices."""
    origin = datetime(2026, 1, 1, tzinfo=timezone.utc)

    def sample(second, ac_wh, charging):
        return Sample(origin + timedelta(seconds=second), ac_wh, 1900 if charging else 28, -1800 if charging else 0)

    def complete(interrupted=False):
        meter = ChargeMeter()
        meter.update(sample(-2, 1000, False))
        for second in range(0, 3600, 2):
            if interrupted and second == 10:
                meter.update(None)
            meter.update(sample(second, 1000 + 1900 * second / 3600, True))
        meter.update(sample(3600, 2900, False))
        return meter.update(sample(3660, 2901, False))

    result = complete()
    bad = complete(True)
    pause = ChargeMeter()
    pause.update(sample(-2, 1000, False))
    pause.update(sample(0, 1000, True))
    pause.update(sample(2, 1001, False))
    for second in range(4, 30, 2):
        pause.update(sample(second, 1001, False))
    pause.update(sample(30, 1001, True))
    return {
        "tellerstanden_en_verlies": (
            result["shelly_begin_wh"] == 1000
            and result["shelly_einde_wh"] == 2900
            and result["afgenomen_ac_kwh"] == 1.9
            and result["geladen_dc_kwh"] == 1.8
            and result["verlies_wh"] == 100
            and result["verlies_pct"] == 5.26
        ),
        "onderbreking_markeren": bad["verlies_pct"] is None,
        "korte_pauze_samenvoegen": pause.status == "Laden" and pause.start.ac_wh == 1000,
    }

async def test_dispatch_encoding():
    """Verify the shared Reader register encoding with an in-memory writer."""
    from custom_components.vitapower_reader.coordinator import dispatch_frame

    limits = (10, 100, 2000, 2000, 100)
    registers = [(0x0880, dispatch_frame(watts, 60, limits)) for watts in (-2000, 500, 0)]
    if dispatch_frame(500, 60, (16, 90, 1000, 750, 100))[6] != 40:
        return False
    if dispatch_frame(-500, 60, (16, 90, 1000, 750, 100))[6] != 225:
        return False
    for watts in (-2001, 2001, 99):
        try:
            dispatch_frame(watts, 60, limits)
        except ValueError:
            continue
        return False
    return registers == [
        (0x0880, [1, 0, 30000, 0, 0, 2, 250, 0, 60]),
        (0x0880, [1, 0, 32500, 0, 0, 2, 25, 0, 60]),
        (0x0880, [1, 0, 32000, 0, 0, 2, 25, 0, 60]),
    ]
