# Testen en diagnose

Voer de opdrachten uit de [README](../README.md) uit vanuit de projectmap. Gebruik Python zonder optimalisatie omdat de tests asserts gebruiken.

| Test | Wat wordt gecontroleerd |
|---|---|
| check.py | Python-syntaxis, JSON, YAML, Jinja-syntaxis, include, MQTT-topic en vindplaatsen van de Modbus-client |
| reader.py | Echte Reader-logica met een nepclient, zes blokken per leesronde, schrijfopdrachten, grenzen en gelijktijdigheid |
| controller.py | Planning, beslissingen, grenzen en voorspellingen met gesimuleerde invoer |
| measurement.py | Integratie van vermogen, meetgaten, tellers en laden bij 100% |
| mqtt.py | Verwerking van berichten en reservepad met gesimuleerde invoer |

De tests laden geselecteerde functies uit de broncode en vervangen Home Assistant-afhankelijkheden. Ze testen geen configuratiestroom, fysieke timing, apparaatfirmware of netwerk. De gesimuleerde Reader voerde 60 leesacties en 10 schrijfacties uit met maximaal één bewerking tegelijk. Dat sluit een externe tweede client niet uit.

## Controle zonder opdrachten

- Controleer na een uitrol dat er één Reader is en geen verbindingsfouten zijn. Vergelijk het tijdstip van SOC, de BMS-limieten en de netmeting. Gebruik geen aparte Modbus-viewer.
- Bekijk het oplopende MQTT-volgnummer, de meetleeftijd en de fasevermogens. Controleer of A reageert op de accu en B op huisverbruik. Vergelijk de som met P1 en houd rekening met ongelijke meetmomenten.
- Controleer de zes dashboardweergaven op ontbrekende entiteiten, eenheden en tijdzone. Vergelijk een goedkoop uur met de prijsplanning en controleer de reden in de regelstatus.
- Onderzoek bij uitblijvend ontladen eerst start en einde, automatisch regelen, de wachttijd na laden, SOC, BMS, huisvraag en teruglevering. Kijk bij dynamisch ontladen ook naar de vrijgave en kostprijs. Controleer bij herstart de resterende tijd van het plan.

## Bij ontbrekend verlies of een lege curve

1. Vergelijk sensor.vitapower_laatste_laadverlies en sensor.vitapower_laatste_ontlaadverlies met de juiste sessiedatum. Wacht tot de sessie is afgesloten.
2. Ontbreekt ACCU DC, controleer sensor.batterijvermogen en de Reader. Shelly levert alleen de AC-kant. Controleer per bron de grootste onderbreking en geschatte tijd. Vergelijk de teller apart.
3. Voor de laadcurve is een verse 100%-meting tijdens een herkende laadsessie nodig. Vergelijk daarna de extra Wh, AC en DC, BMS-ruimte en eindtijd. Een dalend toegestaan maximum bewijst op zichzelf geen energiestroom.
4. Een eventuele nieuwe fysieke proef vereist een afzonderlijke opdracht. Leg vooraf instellingen en looptijd vast, gebruik uitsluitend de bestaande bediening, bewaak de reactie en controleer daarna stop, herstel en historie. Noteer geen ruwe meetreeksen of identificerende gegevens in Git.
