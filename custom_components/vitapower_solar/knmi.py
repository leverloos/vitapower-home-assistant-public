"""Local KNMI Cy43 P1 adapter. Only hourly radiation for one grid point is cached."""
from datetime import datetime, timezone
from math import sin, cos, radians, pi
import time
import asyncio
from urllib.parse import quote
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store

BASE = "https://api.dataplatform.knmi.nl/open-data/v1/datasets/harmonie_arome_cy43_p1/versions/1.0/files"
ANON = ""  # Configure the KNMI API key locally in the integration options.

def uint(b):
    return int.from_bytes(b, "big")

def signed(b):
    sign = 1 << (len(b)*8-1)
    return (uint(b) & (sign-1)) * (-1 if b[0]&128 else 1)

def unpack(m,lat,lon,locate=False,sample=None):
    p = m[8:8+uint(m[8:11])]
    if p[8]!=117 or p[9]!=105 or uint(p[10:12]) or p[20]!=4:
        return
    if p[17]!=1 or not p[7]&128:
        raise ValueError("Onbekende GRIB-tijdstap")
    run = datetime((p[24]-1)*100+p[12],*p[13:17],tzinfo=timezone.utc)
    pos = 8+len(p)
    g = m[pos:pos+uint(m[pos:pos+3])]
    pos += len(g)
    if g[5]!=0 or g[27]&48:
        raise ValueError("Onbekend KNMI-rooster")
    nx,ny = uint(g[6:8]),uint(g[8:10])
    y0,x0,y1,x1 = [signed(g[j:j+3])/1000 for j in (10,13,17,20)]
    x0,x1 = [(x+180)%360-180 for x in (x0,x1)]
    x = round((lon-x0)*(nx-1)/(x1-x0))
    y = round((lat-y0)*(ny-1)/(y1-y0))
    if not (0<=x<nx and 0<=y<ny):
        raise ValueError("Buiten KNMI-rooster")
    idx = y*nx+x
    if p[7]&64:
        bitmap = m[pos:pos+uint(m[pos:pos+3])]
        pos += len(bitmap)
        if not bitmap[6+idx//8] & (128>>(idx%8)):
            raise ValueError("Roosterpunt ontbreekt")
        idx = uint(bitmap[6:6+idx//8]).bit_count() + (bitmap[6+idx//8]>>(8-idx%8)).bit_count()
    b = m[pos:]
    if b[3]&192:
        raise ValueError("Onbekende GRIB-compressie")
    ref = (-1 if b[6]&128 else 1)*uint(b[7:10])*16.0**((b[6]&127)-70)
    bits = b[10]
    off,skip = divmod(idx*bits,8)
    width = (skip+bits+7)//8
    if locate:
        return pos+11+off,width
    raw = (uint(b[11+off:11+off+width] if sample is None else sample)>>(8*width-skip-bits)) & ((1<<bits)-1)
    value = (ref+raw*2.0**signed(b[4:6]))*10.0**(-signed(p[26:28]))
    return int(run.timestamp()),p[18],p[19],value

async def extract(response,lat,lon):
    # Scan uncompressed TAR members sequentially, without writing the national grid.
    buf = bytearray()
    fields = {}
    total = 0
    async for chunk in response.content.iter_chunked(262144):
        total += len(chunk)
        if total>1500000000:
            raise ValueError("KNMI-bestand te groot")
        buf.extend(chunk)
        while len(buf)>=8:
            i = buf.find(b"GRIB")
            if i<0:
                del buf[:-3]
                break
            del buf[:i]
            if len(buf)<8:
                break
            n = uint(buf[4:7])
            if buf[7]!=1 or not 50<=n<=8000000:
                del buf[:4]
                continue
            if len(buf)<n:
                break
            if buf[n-4:n]!=b"7777":
                del buf[:4]
                continue
            if buf[16]==117:
                info = unpack(buf[:n],lat,lon)
                if info:
                    run,a,h,val = info
                    fields[h]=(a,val)
            del buf[:n]
    if len(fields)<24:
        raise ValueError(f"GRIB: {len(fields)} stralingsvelden, {total//1000000} MB")
    ghi = {}
    for h,(a,v) in fields.items():
        if h<1:
            continue
        if a==h-1:
            diff=v
        elif a==0 and h-1 in fields and fields[h-1][0]==0:
            diff=v-fields[h-1][1]
        else:
            continue
        if -3600<=diff<=1500*3600:
            ghi[run+(h-1)*3600]=max(0,diff/3600)
    if len(ghi)<24 or run<time.time()-86400:
        raise ValueError("Onvolledige of oude KNMI-run")
    return run,ghi,total


class LayoutError(ValueError):
    """No safe partial decoding possible for this layout."""

async def selective(session,url,lat,lon):
    started=time.monotonic()
    size=body=headers=calls=0
    async def part(start,n):
        nonlocal size,body,headers,calls
        if start<0 or not 1<=n<=1000000 or body+n>6000000 or calls>=650:
            raise LayoutError("Limiet deelverzoeken")
        if calls:
            await asyncio.sleep(.075)
        calls+=1
        async with session.get(url,headers={"Range":f"bytes={start}-{start+n-1}",
                               "Accept-Encoding":"identity"},timeout=20) as r:
            if r.status==200:
                r.close()
                raise LayoutError("Geen deeloverdracht")
            if r.status!=206:
                raise ValueError(f"KNMI HTTP {r.status}")
            cr=r.headers.get("Content-Range","")
            if not size:
                size=int(cr.split("/")[-1])
            if cr!=f"bytes {start}-{start+n-1}/{size}":
                raise ValueError("Onjuist bytebereik")
            headers+=sum(len(a)+len(b)+4 for a,b in r.raw_headers)
            block=await r.content.readexactly(n)
            body+=len(block)
            return block

    def target(head):
        return (head[:4]==b"GRIB" and head[7]==1 and
                head[16:20]==bytes([117,105,0,0]) and head[28]==4)
    pos=0
    hint=None
    run=None
    fields={}
    while len(fields)<60 and (not size or pos+1792<=size):
        buf=await part(pos,1792)
        while True:
            if not any(buf[:512]):
                raise LayoutError(f"Archief eindigt na {len(fields)} uren")
            length=int(buf[124:136].strip(b"\x00 "),8)
            start=pos+512
            pos=start+((length+511)//512)*512
            if pos>size:
                raise LayoutError("Onjuiste TAR-lengte")
            if buf[512:516]==b"GRIB":
                break
            if pos-start+512+704>len(buf):
                buf=None
                break
            buf=buf[pos-start+512:]
        if buf is None:
            continue
        first=buf[512:]
        if first[26:28]==b"\0\0" and first[17]==1:
            continue
        at=start
        head=first
        if hint and hint+192<=length:
            candidate=await part(start+hint,192)
            if target(candidate):
                at=start+hint
                head=candidate
        while not target(head):
            n=uint(head[4:7])
            if head[:4]!=b"GRIB" or head[7]!=1 or n<50 or at+n+50>start+length:
                raise LayoutError("Stralingsveld ontbreekt")
            at+=n
            head=await part(at,192)
        hint=at-start
        n=uint(head[4:7])
        if n<50 or n>8000000 or at+n>start+length:
            raise LayoutError("Ongeldige GRIB-lengte")
        if head[27]==0:
            continue
        bpos=8+uint(head[8:11])
        bpos+=uint(head[bpos:bpos+3])
        if head[15]&64:
            bpos+=uint(head[bpos:bpos+3])
        if bpos+11>len(head):
            head=await part(at,bpos+11)
        offset,width=unpack(head,lat,lon,locate=True)
        if not 0<=offset<=n-4-width:
            raise LayoutError("Ongeldige puntpositie")
        sample=await part(at+offset,width) if width else b""
        stamp,a,h,v=unpack(head,lat,lon,sample=sample)
        if run is None:
            run=stamp
        if stamp!=run or not 1<=h<=60 or h in fields:
            raise LayoutError("Inconsistente modelrun")
        fields[h]=(a,v)
    if len(fields)!=60:
        raise LayoutError(f"Slechts {len(fields)} van 60 uur")
    values={}
    for h in range(1,61):
        a,v=fields[h]
        if a==h-1:
            diff=v
        elif a==0 and fields[h-1][0]==0:
            diff=v-fields[h-1][1]
        else:
            raise LayoutError("Onbekend stralingsinterval")
        if not -3600<=diff<=1500*3600:
            raise ValueError("Ongeldige stralingswaarde")
        values[run+(h-1)*3600]=max(0,diff/3600)
    return run,values,size,dict(mode="Selectief",calls=calls,body=body,headers=headers,
                                 seconds=round(time.monotonic()-started,1))

async def source_url(session,name,token):
    path=BASE+"/"+quote(name,safe="")+"/url"
    async with session.get(path,headers={"Authorization":token or ANON},timeout=25) as r:
        if r.status!=200:
            raise ValueError(f"KNMI API HTTP {r.status}")
        return (await r.json())["temporaryDownloadUrl"]

async def compare(session,data,token):
    url=await source_url(session,data["name"],token)
    run,values,size,stats=await selective(session,url,*data["point"])
    if run!=data["run"] or size!=data["size"]:
        raise ValueError("Vergelijkingsbestand wijkt af")
    error=max(abs(data["ghi"][str(k)]-v) for k,v in values.items())
    if error>1e-6:
        raise ValueError(f"Afwijking {error:.6f} W/m²")
    stats["verified"]=len(values)
    return stats

def summary(stats):
    return (f"{stats['verified']}/60 gelijk · {stats['calls']} verzoeken · "
            f"{stats['body']} B inhoud + {stats['headers']} B antwoordheaders · {stats['seconds']} s")

async def range_test(hass,token):
    from homeassistant.components import persistent_notification
    try:
        data=await Store(hass,1,"vitapower_solar.knmi").async_load()
        text=summary(await compare(async_get_clientsession(hass),data,token))
    except Exception as exc:
        text=reason(exc)
    persistent_notification.async_create(hass,text,"KNMI deelmeting","vitapower_range_test")

def reason(exc):
    return str(exc)[:100] if type(exc) in (ValueError,LayoutError) else type(exc).__name__

async def radiation(hass,lat,lon,token=None):
    lock=hass.data.setdefault("vitapower_solar_fetch_lock",asyncio.Lock())
    async with lock:
        return await fetch(hass,lat,lon,token)

async def fetch(hass,lat,lon,token):
    if not token:
        raise ValueError("Configureer een KNMI-sleutel in de integratieopties")
    store=Store(hass,1,"vitapower_solar.knmi")
    data=await store.async_load() or {}
    if data.get("point")!=[lat,lon]:
        data={}
    now=time.time()
    session=async_get_clientsession(hass)
    warning=""
    try:
        if data and not data.get("stats") and now-data.get("at",0)<11*3600:
            from homeassistant.components import persistent_notification
            stats=await compare(session,data,token)
            data["stats"]=stats
            await store.async_save(data)
            persistent_notification.async_create(hass,summary(stats),"KNMI deelmeting","vitapower_range_test")
        if now-data.get("at",0)>=11*3600:
            async with session.get(BASE+"?maxKeys=1&orderBy=created&sorting=desc",
                                   headers={"Authorization":token or ANON},timeout=25) as r:
                if r.status!=200:
                    raise ValueError(f"KNMI API HTTP {r.status}")
                name=(await r.json())["files"][0]["filename"]
            if name!=data.get("name"):
                url=await source_url(session,name,token)
                try:
                    run,values,size,stats=await selective(session,url,lat,lon)
                except LayoutError:
                    if data and now-data["run"]<20*3600:
                        raise
                    async with session.get(url,timeout=420) as response:
                        if response.status!=200:
                            raise ValueError(f"KNMI HTTP {response.status}")
                        run,values,size=await extract(response,lat,lon)
                    stats=dict(mode="Volledig",body=size,headers=0,calls=1)
                if len(values)!=60 or run<now-86400 or run<data.get("run",0):
                    raise ValueError("Verouderde of onvolledige run")
                merged={int(k):v for k,v in data.get("ghi",{}).items()}
                merged.update(values)
                data=dict(name=name,run=run,point=[lat,lon],size=size,stats=stats,
                          ghi={str(k):v for k,v in merged.items() if k>now-90000})
            data["at"]=now
            await store.async_save(data)
    except Exception as exc:
        warning=reason(exc)
        if not data:
            raise ValueError(warning) from None
    if now-data["run"]>86400:
        raise ValueError("KNMI-model ouder dan 24 uur")
    stats=data.get("stats",{})
    if stats.get("mode")=="Volledig":
        warning=warning or "Volledige download wegens bestandsindeling"
    return data["run"],{int(k):v for k,v in data["ghi"].items()},warning,data["size"],stats

def tilted(ts,ghi,lat,lon,tilt,azimuth):
    """NOAA solar position, Erbs diffuse fraction and isotropic sky, south = 0."""
    if ghi<=0:
        return 0
    f = datetime.fromtimestamp(ts+1800,timezone.utc)
    g = 2*pi/365*(f.timetuple().tm_yday-1+(f.hour-11.5)/24)
    eq = 229.18*(.000075+.001868*cos(g)-.032077*sin(g)-.014615*cos(2*g)-.040849*sin(2*g))
    d = .006918-.399912*cos(g)+.070257*sin(g)-.006758*cos(2*g)+.000907*sin(2*g)-.002697*cos(3*g)+.00148*sin(3*g)
    h = radians(15*(f.hour-11.5)+lon+eq/4)
    l,b,a = map(radians,(lat,tilt,azimuth))
    z = sin(l)*sin(d)+cos(l)*cos(d)*cos(h)
    south = sin(l)*cos(d)*cos(h)-cos(l)*sin(d)
    west = cos(d)*sin(h)
    incidence = z*cos(b)+sin(b)*(south*cos(a)+west*sin(a))
    kt = min(1,ghi/(1361*(1+.033*cos(g))*max(.065,z)))
    kd = 1-.09*kt if kt<=.22 else (.9511-.1604*kt+4.388*kt**2-16.638*kt**3+12.336*kt**4 if kt<=.8 else .165)
    if z<.065:
        kd=1
    return ghi*((1-kd)*max(0,incidence)/max(z,.065)+kd*(1+cos(b))/2+.2*(1-cos(b))/2)
