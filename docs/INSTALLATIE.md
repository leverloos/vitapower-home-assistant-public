# Installatie en herstel

Dit is een broncodeproject voor een bestaande Home Assistant-installatie. Gebruik de map config als voorbeeld bij het samenvoegen. Kopieer nooit een volledige werkmap over de configuratie van het huis.

## Vooraf

1. Noteer de actieve revisie, versies, ingestelde grenzen, lopende plannen, entity-ID's en de stand van de bediening. Maak een lokale back-up inclusief instellingen, dashboard en Shelly-script. Bevestig dat herstel mogelijk is.
2. Kies een onderhoudsmoment zonder actieve opdracht. Controleer het werkelijke vermogen, zet automatisch regelen uit en controleer ook handmatige plannen. Een al verzonden opdracht kan nog lopen.
3. Controleer of er al een Reader draait. Werk die bij op dezelfde installatie. Laat een tweede omgeving alleen offline met testdata draaien. Ook de standaard Modbus-integratie mag dit apparaat niet gelijktijdig benaderen.
4. Gebruik Home Assistant met een compatibele pymodbus die device_id ondersteunt. De Reader declareert geen installatieversie in het manifest. Controleer de aanwezige afhankelijkheid vooraf. De ontwikkelvereisten zijn uitsluitend voor de tests.

## Lokale onderdelen

De prijskaart gebruikt de externe frontendkaart `custom:zonneplan-price-card`. Installeer deze apart of vervang de kaart door een standaard entiteitenkaart met sensor.energieprijs. De grafiek is optioneel. Pas de P1-verwijzing sensor.alphaess_p1_totaalvermogen aan je eigen bron aan.

- Gebruik de bestaande prijsbron of [Budget Thuis Prijzen](https://github.com/Sarnog/budget_thuis_prijzen). De referentieversie is 0.6.2. Configureer afname, teruglevering en de P1-netmeting lokaal.
- Gebruik een lokale MQTT-broker en de MQTT-integratie van Home Assistant. Beperk de broker tot het LAN en gebruik een apart account voor de Shelly. Poort 1883 zonder TLS biedt geen versleuteling. Neem inloggegevens niet op in het script.
- Controleer het eenfaseprofiel en de klok van de Shelly. Stem het topic in [het script](../shelly/vitapower.js) en [beide MQTT-velden](../config/configuration.fragment.yaml) op elkaar af. Behoud bij een update het bestaande lokale topic aan beide kanten. Schakel automatisch starten van één script in. Controleer dat seq oploopt en alle drie kanalen aanwezig zijn.
- Voor optionele HTTP-reserve kopieer je local_settings.example naast het origineel naar local_settings.py in de Energy Manager. Vul daar de lokale URL in. Bewaar dit genegeerde bestand ook bij volgende updates. Zonder dit bestand blijft MQTT de enige bron voor deze invoer.
- Voor KNMI is een eigen sleutel via de integratieopties nodig. Configureer dakvlakken, oriëntatie en Wp. Laat de zoncorrectie uit zolang de PV-configuratie fictief is.

## Bestanden en eerste start

1. Plaats de vier mappen uit custom_components onder /config/custom_components op Home Assistant. Behoud de mapnamen. Verwijder bij updates oude projectbestanden die niet meer bij de gekozen revisie horen, na vergelijking met de back-up.
2. Plaats config/vitapower_sturing.yaml in /config en voeg de secties uit config/configuration.fragment.yaml samen met de bestaande configuration.yaml. Houd één hoofdsectie per sleutel. Controleer dat de package naar de meegeleverde dispatch.yaml verwijst. Laad geen oude meetpackage ernaast.
3. Voeg de inhoud van config/scripts.yaml samen met de bestaande scripts bij gebruik van `script: !include scripts.yaml`. Controleer eerst of de twee helpers uit config/helpers.yaml bestaan. Bij een nieuwe installatie kun je het bestand als /config/helpers.yaml plaatsen en onder homeassistant.packages de regel `vitapower_helpers: !include helpers.yaml` toevoegen. Voorkom dubbele helpers.
4. Gebruik de configuratiecontrole in Home Assistant en los fouten vóór een herstart op. Controleer na de herstart eerst de bediening en het logboek. Voeg ontbrekende integraties toe via Instellingen → Apparaten en diensten. Begin met Batterij- en huismetingen, daarna Batterij aansturing, Batterij Diagnose en Solar Forecast · Simulatie. De Reader gebruikt standaard TCP 502, apparaat 85 en 10 s meetinterval. Controleer deze waarden voor het betreffende toestel.
5. Maak voor een nieuwe installatie een apart dashboard met URL dashboard-energie en gebruik config/dashboard.yaml in de ruwe configuratie-editor. Maak bij een bestaand dashboard eerst een export en vergelijk de zes weergaven. Behoud eigen kaarten.
6. Loop de tabel hieronder na via Ontwikkelaarstools → Toestanden. Controleer bij Automatisch uit ook of de laadplanning uit is. Volg [de controles](TESTEN.md) voordat je de eerder gewenste bediening herstelt.

## Koppelingen die vaak per installatie verschillen

| Verwachte entiteit | Vereiste controle |
|---|---|
| sensor.energieprijs | Actueel tarief in €/kWh met raw_today en raw_tomorrow. Per uur start, end en value. Alleen een numerieke prijs is onvoldoende. |
| sensor.meterkast_budget_thuis_prijzen_huidige_prijs | Prijsweergave op dashboard. Controleer ook de afzonderlijke terugleverprijs. |
| sensor.batterijlading en sensor.acculading | Controleer beide verwijzingen naar SOC in %. Pas de koppelingen aan als de Reader slechts één naam levert. |
| sensor.batterijcapaciteit en sensor.batterijvermogen | Bruikbare capaciteit in kWh en DC-vermogen in W, positief bij ontladen. |
| sensor.maximaal_laadvermogen_bms en sensor.maximaal_ontlaadvermogen_bms | Actuele limieten in W. Onbekend is geen vrijgave. |
| sensor.gemiddelde_batterijkostprijs | Controleer beginwaarde en valuta per kWh. |
| sensor.vitapower_mqtt_ingang en sensor.vitapower_shelly | Volgnummer, bron, meetmoment en kanalen. |
| sensor.vitapower_regelstatus en sensor.vitapower_doelvermogen | Reden en gevraagd vermogen. Vergelijk met de werkelijke reactie. |

De opties van de advieslaag veranderen vaste namen in de controller niet automatisch. Vergelijk ook de constanten in controller.py en de verwijzingen in het dashboard en Diagnose. Herstel een ontbrekende bron bij de koppeling. Gebruik geen kunstmatige nulwaarden om een controle te laten slagen.

## Terug naar de vorige versie

Laat de regeling uit bij storingen. Controleer openstaande opdrachten en het gemeten vermogen via de bestaande Reader. Herstel de vier componentmappen, lokale opties, het topic, script en YAML uit dezelfde back-up. Controleer de configuratie en herstart gecontroleerd. Bevestig één Reader, verse waarden, eerdere plannen en ingestelde grenzen. Noteer de mislukte versie en hersteluitkomst in je lokale beheerlogboek. Een Git-revert alleen verandert de draaiende installatie niet.
