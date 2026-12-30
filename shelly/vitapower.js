// VitaPower - measurement only, single-phase profile
let seq = 0;
Timer.set(1000, true, function () {
  seq++;
  if (!MQTT.isConnected()) return;
  let sys = Shelly.getComponentStatus("sys");
  if (!sys || !sys.unixtime) return;
  let msg = {v:1, seq:seq, ts:sys.unixtime, up:sys.uptime, ch:[]};
  for (let i=0; i<3; i++) {
    let a = Shelly.getComponentStatus("em1", i);
    let e = Shelly.getComponentStatus("em1data", i);
    if (!a || !e || (a.errors && a.errors.length)) return;
    msg.ch.push([i,a.act_power,a.voltage,a.current,a.aprt_power,a.pf,a.freq,e.total_act_energy,e.total_act_ret_energy]);
  }
  MQTT.publish("vitapower/batterij/meter/v1",JSON.stringify(msg),0,false);
});
