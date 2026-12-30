"""Aanpasbare simulatie per omvormer."""
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector

def number(a,b):
    return selector.NumberSelector(selector.NumberSelectorConfig(min=a,max=b,step=1,mode=selector.NumberSelectorMode.BOX))

COUNT = "Aantal dakvlakken"
LIMIT = "Omvormer AC in watt (0 = onbeperkt)"
LOSS = "Systeemverlies in procent"
FIELDS = [("Panelen", 0, 1000, 0), ("Wp per paneel", 1, 1500, 450),
          ("Helling (0 plat, 90 verticaal)", 0, 90, 35),
          ("Richting (90 O, 180 Z, 270 W)", 0, 360, 180),
          ("Extra schaduwverlies in procent", 0, 100, 0)]

def schema(data):
    fields = {}
    def add(key, low, high, default):
        fields[vol.Required(key, default=data.get(key,default))] = number(low,high)
    add(COUNT,1,12,1)
    add(LIMIT,0,500000,0)
    add(LOSS,0,99,12)
    for i in range(1,int(data.get(COUNT,1))+1):
        for name, low, high, default in FIELDS:
            add(f"Dak {i} · {name}",low,high,default)
    return vol.Schema(fields)

class SolarFlow(config_entries.ConfigFlow, domain="vitapower_solar"):
    VERSION = 1

    draft = None
    async def async_step_user(self,user_input=None):
        if user_input is not None:
            if int(user_input[COUNT]) != int((self.draft or {}).get(COUNT,1)):
                self.draft = user_input
                return self.async_show_form(step_id="user",data_schema=schema(user_input))
            return self.async_create_entry(title="Solar Forecast · Simulatie",data={},options=user_input)
        return self.async_show_form(step_id="user",data_schema=schema({}))

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return Settings()

SECRET = "KNMI Open Data API-sleutel (leeg = behouden)"
TEST = "Eenmalig deeloverdracht testen"
REMOVE = "Eigen sleutel verwijderen"

def options_schema(data):
    fields = dict(schema(data).schema)
    fields[vol.Optional(SECRET)] = selector.TextSelector(
        selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD))
    fields[vol.Optional(TEST,default=False)] = bool
    if data.get("api_key"):
        fields[vol.Optional(REMOVE,default=False)] = bool
    return vol.Schema(fields)

class Settings(config_entries.OptionsFlow):
    draft = None
    async def async_step_init(self,user_input=None):
        data = dict(self.draft or self.config_entry.options)
        if user_input is not None:
            token = (user_input.pop(SECRET,None) or "").strip()
            test = user_input.pop(TEST,False)
            clear = user_input.pop(REMOVE,False)
            if clear:
                data.pop("api_key",None)
            elif token:
                data["api_key"]=token
            changed = int(user_input[COUNT]) != int(data.get(COUNT,1))
            data.update(user_input)
            if changed:
                self.draft = data
                return self.async_show_form(step_id="init",data_schema=options_schema(data))
            if test:
                from .knmi import range_test, ANON
                self.hass.async_create_task(range_test(self.hass,data.get("api_key") or ANON))
            return self.async_create_entry(title="",data=data)
        return self.async_show_form(step_id="init",data_schema=options_schema(data))
