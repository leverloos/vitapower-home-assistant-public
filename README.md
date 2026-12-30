# VitaPower Community voor Home Assistant

**v0.1.0-rc.1** · Offline getest. Deze distributie is nog niet op een schone Home Assistant-installatie met hardware gevalideerd. Er is nog geen stabiele release.

Dit project stuurt een AlphaESS VitaPower 3600 AC aan op basis van dynamische uurprijzen, huisverbruik en eventueel verwachte zonneproductie. Het meet ook hoeveel energie de accu en de omvormer tijdens het laden en ontladen uitwisselen. Het energiedashboard is ingericht voor een breed tabletscherm.

**Er mag maximaal één Modbus-verbinding met de accu bestaan.** Alleen de Reader opent die verbinding. Ook een losse uitleestool, een tweede Home Assistant of een testscript op een laptop telt mee.

## Waar begin ik?

| Ik wil… | Lees eerst |
|---|---|
| Weten waarom de accu nu laadt, wacht of ontlaadt | [Werking en beslisregels](docs/WERKING.md) |
| Installeren of teruggaan naar de vorige versie | [Installatie en herstel](docs/INSTALLATIE.md) |
| Een afwijking onderzoeken of een wijziging testen | [Testen en diagnose](docs/TESTEN.md) |
| Zien wat er is gewijzigd | [Changelog](CHANGELOG.md) |
| Een wijziging indienen | [Samenwerken](CONTRIBUTING.md) |

## Wat zit erin?

| Onderdeel | Verantwoordelijkheid |
|---|---|
| [Reader](custom_components/vitapower_reader) | Leest BMS en omvormer, valideert opdrachten en beheert de enige Modbus-client. |
| [Energy Manager](custom_components/vitapower_energy_manager) | Maakt het prijsplan, voorspelt verbruik, verwerkt de Shelly en stuurt de Reader aan. |
| [Diagnose](custom_components/vitapower_diagnostics) | Controleert de reactie, berekent verliezen, bewaart sessies en meet de laadcurve vanaf 100% SOC. |
| [Solar Forecast](custom_components/vitapower_solar) | Vergelijkt KNMI met Open-Meteo op basis van de dakvlakken. |
| [Shelly-script](shelly/vitapower.js) | Publiceert de drie kanalen iedere seconde op lokale MQTT. |
| [Configuratie en dashboard](config) | Helpers, eventsensoren, handbediening, registratie en zes dashboardweergaven. |

De regeling draait lokaal. Voor nieuwe prijzen en weersverwachtingen zijn externe bronnen nodig. De repository bevat de projectbestanden en configuratievoorbeelden. Home Assistant bewaart gebruikers, integratie-instellingen, historie en sleutels lokaal.

## Snel de code controleren

Gebruik Python 3.11 of nieuwer met een eigen virtuele omgeving. Voer deze opdrachten uit vanuit de hoofdmap.

```sh
python -m pip install -r requirements-dev.txt
python tests/check.py
node --check shelly/vitapower.js
```

De Python-tests gebruiken gesimuleerde meetgegevens. Ze maken geen verbinding met de accu, de broker of Home Assistant. Node controleert de syntaxis van het Shelly-script. De testomgeving vervangt geen Home Assistant-configuratiecontrole.

## Dashboard

De twee uitsneden van Home Assistant gebruiken fictieve meetwaarden, prijzen, schakelstanden en tijden. De zes weergaven zijn VitaPower, Zonneprognose, Instellingen, Diagnose, Huisverbruik en Zonnebalans.

![Accu, stroomprijs en automatisch regelen met fictieve waarden](docs/overzicht.jpg)

![Voorbeeld van laadgeschiedenis en bediening](docs/sessies.jpg)

## Compatibiliteit

Deze onafhankelijke communityversie gebruikt een Shelly Pro 3EM met drie afzonderlijke eenfasekanalen, lokale MQTT, een prijsbron met uurwaarden en een VitaPower 3600 AC. Controleer vóór installatie de [registerinterpretatie](docs/MODBUS.md), firmware, meetrichting en [benodigde entiteiten](docs/INSTALLATIE.md). De integratie kan echte laad- en ontlaadopdrachten versturen. Vol vermogen kan teruglevering veroorzaken.

## Feedback

Een fout gevonden of een beter idee voor de regeling? Maak een [issue](https://github.com/leverloos/vitapower-home-assistant-public/issues/new/choose) aan of bekijk [hoe je kunt bijdragen](CONTRIBUTING.md). Deel alleen fictieve voorbeelden.
