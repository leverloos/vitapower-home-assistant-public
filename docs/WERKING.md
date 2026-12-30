# Van meting naar opdracht

```mermaid
flowchart TD
  S[Shelly Pro 3EM] --> M[Lokale MQTT]
  M --> H[ShellyMeter]
  P[Uurprijzen en kostprijs] --> C[Controller]
  H --> C
  H --> V[Verbruiksprofiel]
  V --> C
  Z[Zonneprognose] --> C
  C --> R[Reader]
  R <-->|Eén Modbus-client| A[VitaPower]
  R --> D[Diagnose en historie]
  H --> D
  D --> U[Dashboard]
  C --> U
```

## Meetpunten en tekens

De kanaalindeling in deze versie volgt het script en de controller. Controleer bij vervanging van de meter altijd de fysieke toewijzing.

| Kanaal | Meting | Positief | Negatief |
|---|---|---|---|
| A, em1:0 | Accu aan AC-zijde | Laden | Ontladen |
| B, em1:1 | Huis | Verbruik | Controleer richting |
| C, em1:2 | Zonnepanelen | Afname | Opwek |

De netto netvraag is A + B + C. De huisvraag na zon is B + C. Bij een huisvraag van 600 W en 200 W opwek resteert 400 W. Bij 90% volgen vraagt de regeling dan maximaal 360 W ontlading. Het Modbus-setpoint en het DC-vermogen gebruiken het omgekeerde teken van A. Een positief setpoint ontlaadt.

Het [script](../shelly/vitapower.js) gebruikt het eenfaseprofiel met drie afzonderlijke em1-componenten. Iedere seconde publiceert het bij geldige klok en beschikbare kanalen één bericht met versie, volgnummer, tijd, uptime en drie rijen. Een rij bevat index, W, V, A, VA, arbeidsfactor, Hz en de twee energietellers in Wh. QoS 0, zonder retain. Het volgnummer kan na herstart opnieuw beginnen.

[shelly_meter.py](../custom_components/vitapower_energy_manager/shelly_meter.py) controleert de inhoud en versheid. Alleen met een lokaal ingestelde URL kan na circa 2,8 s een HTTP-reservemeting volgen met 2 s time-out. De actieve regeling weigert een meting ouder dan 3 s. Recorder slaat de drie snelle entiteiten uit het configuratiefragment over. Dat verandert de algemene bewaartermijn van Home Assistant niet.

## Prijzen en planning

De advieslaag berekent onder meer de gemiddelde kostprijs. De actieve [controller](../custom_components/vitapower_energy_manager/controller.py) beoordeelt iedere seconde de instellingen, planning en actuele meetwaarden. Controleer bij verschillende uitkomsten eerst de bronentiteiten van beide lagen.

1. De planner controleert de aaneensluiting van de uurprijzen. De gebruikelijke horizon is 30 uur. De twee goedkoopste uren binnen dit verschuivende venster kunnen op verschillende kalenderdagen vallen.
2. De prijsgrens voor dynamische ontlading is gemiddelde kostprijs gedeeld door 0,90, maal 1 plus het ingestelde voordeel als fractie. Bij € 0,18/kWh en 20% voordeel is dit € 0,24/kWh.
3. De beschikbare energie boven de ondergrens is capaciteit in kWh maal het verschil in procentpunten gedeeld door 100. Bij een verwacht tekort vóór de goedkope uren kan de planner eerder bijladen met een apart, begrensd doel.
4. De verbruiksprognose gebruikt maximaal 28 dagen historie van B, een opstartschatting en vergelijkbare uren op week- of weekenddagen. De gewogen mediaan gebruikt maximaal 14 vergelijkbare waarden. Vanaf drie voorbeelden kan een voorspelling ontstaan. Beoordeel de gemiddelde absolute fout ook tegenover de referentie van zes uur. Voor vertrouwen zijn minimaal 24 vergelijkingen en een betere foutscore nodig.
5. Bij een actief zonneprofiel, geïnstalleerd vermogen en voldoende vertrouwen kan de planner ruimte overlaten voor zon. Met twee bronnen rekent hij voorzichtig met 80% van de laagste prognose, met één bron met 60%. Controleer de scenario's in [solar_balance.py](../custom_components/vitapower_energy_manager/solar_balance.py).

## Bediening en herstel

- Voor dynamisch ontladen moeten automatisch regelen en de ontlaadvrijgave aan staan. Bij teruglevering pauzeert huisvolgend ontladen. De regelaar rondt ontlaadvermogen naar beneden af op 10 W. Na laden geldt een wachttijd van standaard vijf minuten.
- Een geldig handmatig ontlaadvenster heeft binnen de automatische regeling voorrang. Huisverbruik volgen beperkt het vermogen. Vol vermogen kan terugleveren. Controleer start, einde en vrijgave na een wijziging. Na een herstart kan de controller binnen een nog geldig venster opnieuw beslissen zodra instellingen en metingen beschikbaar zijn.
- Voor de aparte eenmalige laadplanning moet automatisch regelen uit staan. Kies een start meer dan 30 s vooruit. De starttolerantie is vijf minuten en de looptijd twee uur. Een al gestarte losse laadopdracht wordt niet gegarandeerd hervat. Controleer vóór handbediening ook eventuele geplande opdrachten.
- De regelaar begrenst op instellingen, actuele BMS-ruimte en maximaal 2.000 W. De instelbare minimumvraag is minstens 100 W. SOC en BMS-waarden worden op versheid gecontroleerd met een grens van 30 s. Een gewenste 0 W zegt op zichzelf niets over ontvangst door de omvormer.

## Modbus en 100% SOC

De [Reader](../custom_components/vitapower_reader/coordinator.py) bewaakt de toegang en serialiseert lezen en schrijven met een lock. Hij leest zes blokken vanaf 0x0100, 0x0131, 0x0400, 0x0435, 0x0440 en 0x074B. SOC komt uit 0x0102, DC-vermogen uit 0x0126 en de BMS-limieten uit 0x012C en 0x012D. De automatische regeling gebruikt kortlopende opdrachten van 60 s en vernieuwt bij veranderingen of na circa 15 s.

Het frame vanaf 0x0880 bevat negen woorden. Op 0x0882 staat 32000 plus het getekende vermogen in W, op 0x0885 modus 2, op 0x0886 het doel in stappen van 0,4 procentpunt en op 0x0888 de duur in seconden. Bij 10% ontlaadgrens is het doel 25. Op of onder die grens wordt ontladen geweigerd. Een hogere ingestelde ondergrens blijft geldig.

Bij een gewoon laaddoel van 100% schrijft de Reader 250. De controller stopt dan niet uitsluitend omdat de SOC 100% meldt. Een lager ingesteld doel, overbruggingsdoel, zonneplafond, eindtijd of BMS-beperking kan wel ingrijpen. De Reader leest het doel niet terug. De firmware kan de opname zelf beëindigen.

## Energie en verlies

[Diagnose](../custom_components/vitapower_diagnostics/sensor.py) neemt per seconde de laatst beschikbare waarden. De DC-bron kan trager verversen. Per interval geldt Wh = (beginvermogen + eindvermogen) × seconden / 7200, met beide vermogens omgerekend naar de sessierichting. Deel Wh door 1000 voor kWh.

| Richting | Verlies in Wh | Percentage |
|---|---|---|
| Laden | AC in − DC in | 100 × verlies / AC in |
| Ontladen | DC uit − AC uit | 100 × verlies / DC uit |

De cumulatieve AC-teller is een aparte controle na stabilisatie. Bij korte sessies kan de teller nog stilstaan. Een ontbrekende DC-meting is geen 0 Wh. Gaten tot en met 15 s kunnen worden geschat. Een langer gat of meer dan 10% overbrugging per bron verhindert een betrouwbaar verliescijfer.

De diagnose bewaart tien sessies per richting en schrijft tussentijds bij overgangen en ongeveer elke 30 s. Na circa 60 s rust kan de sessie worden afgesloten. Vanaf de eerste verse 100%-meting registreert de diagnose extra energie en een curve met aanvankelijk 15 s tussen punten. Bij 96 punten wordt de reeks ingekort door punten samen te voegen of uit te dunnen. Het dashboard toont een selectie van maximaal acht rijen. Controleer altijd de sessiedatum.
