# Modbus-registers in de Reader

De tabel beschrijft de interpretatie in [sensor.py](../custom_components/vitapower_reader/sensor.py) en [coordinator.py](../custom_components/vitapower_reader/coordinator.py). De adressen zijn de hexadecimale adressen zoals gebruikt door de code. Dit is geen door AlphaESS bevestigde specificatie voor alle firmwareversies. Gebruik alleen de bestaande Reader. Start geen tweede uitleesprogramma.

| Adres | Waarde | Interpretatie |
|---|---|---|
| 0x0100 | Batterijspanning | × 0,1 V |
| 0x0101 | Batterijstroom | Met teken, × 0,1 A |
| 0x0102 | SOC | × 0,1%, dus 1000 betekent 100% |
| 0x0119 | Capaciteit | × 0,1 kWh |
| 0x0126 | DC-vermogen | Met teken, W, positief bij ontladen |
| 0x012C | BMS-laadlimiet | W |
| 0x012D | BMS-ontlaadlimiet | W |
| 0x040C–0x040D | Omvormervermogen | Twee woorden met teken, W |
| 0x0435 | Omvormertemperatuur | × 0,1 °C |

## Aansturing

De Reader schrijft één samenhangend blok van negen woorden vanaf 0x0880. De vaste velden zijn hieronder als codewaarden opgenomen. Hun afzonderlijke betekenis is niet vastgesteld.

| Adres | Inhoud |
|---|---|
| 0x0880 en 0x0881 | 1 en 0 |
| 0x0882 | 32000 plus gevraagd vermogen in W. Negatief laden, positief ontladen, nul voor stop. |
| 0x0883 en 0x0884 | Beide 0 |
| 0x0885 | Modus 2 |
| 0x0886 | Doel in stappen van 0,4 procentpunt. Bij ontladen naar boven afgerond en bij laden naar beneden. Bij stop is dit veld 25. |
| 0x0887 | 0 |
| 0x0888 | Looptijd in seconden |

De uitlezing en het doel hebben dus verschillende schalen. Bij een regulier laaddoel van 100% blijft het doel 250, ook als het meetregister 1000 aangeeft. De software leest 0x0886 niet terug. Vergelijk werkelijke AC- en DC-vermogens, energietoename en resterende looptijd voordat je conclusies trekt over de firmware. Lees ook de [beslisregels](WERKING.md).
