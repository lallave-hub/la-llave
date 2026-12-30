#!/usr/bin/env python3
"""
La Llave – Hub Inmobiliario · sincronización diaria de propiedades.

Lee las propiedades de cada inmobiliaria (Tokko por API, o un JSON ya descargado),
las normaliza a un formato común respetando los datos de origen (moneda, título,
precio) y genera properties.json para la web. Lo que no viene en la descarga
del día queda fuera del sitio (bajas automáticas).

Uso:  python3 sync.py config.json salida.json
"""
import json, os, re, sys, html, urllib.request
from datetime import datetime, timezone

XINTEL_URL = "https://xintel.com.ar/api/?cache=0&json=resultados.fichas&inm={inm}&apiK={key}&pag={pag}"
TOKKO_URL = "https://www.tokkobroker.com/api/v1/property/?format=json&lang=es_ar&limit=500&offset={off}&key={key}"

ACCENTS = {
    "Neuquen": "Neuquén", "Rio Negro": "Río Negro", "Villa El Chocon": "Villa El Chocón",
    "Fernandez Oro": "Fernández Oro", "General Fernandez Oro": "General Fernández Oro",
    "San Patricio Del Chañar": "San Patricio del Chañar", "Rincon De Los Sauces": "Rincón de los Sauces", "San Martin De Los Andes": "San Martín de los Andes", "San Carlos De Bariloche": "San Carlos de Bariloche", "Area Centro": "Área Centro",
}
fix = lambda s: ACCENTS.get(s.strip(), s.strip())


def fetch_tokko(key):
    out, off = [], 0
    while True:
        with urllib.request.urlopen(TOKKO_URL.format(off=off, key=key), timeout=60) as r:
            d = json.load(r)
        out += d["objects"]
        if not d["meta"].get("next"):
            return out
        off += d["meta"]["limit"]


def fetch_xintel(inm, key):
    """Xintel pagina de a 10 fichas: recorre todas las páginas y junta fichas + fotos + características."""
    fichas, imgs, carac, pag = [], [], {}, 0
    while True:
        with urllib.request.urlopen(XINTEL_URL.format(inm=inm, key=key, pag=pag), timeout=60) as r:
            d = json.load(r)["resultado"]
        fichas += d["fichas"]; imgs += d["img"]; carac.update(d.get("caracteristicas") or {})
        nxt = d["datos"].get("SiguientePag", -1)
        if nxt in (-1, None) or nxt <= pag or not d["fichas"]:
            return fichas, imgs, carac
        pag = nxt


def load_xintel_files(paths):
    fichas, imgs, carac, seen = [], [], {}, set()
    for p in paths:
        d = json.load(open(p, encoding="utf-8"))["resultado"]
        for f, im in zip(d["fichas"], d["img"]):
            if f["in_fic"] not in seen:
                seen.add(f["in_fic"]); fichas.append(f); imgs.append(im)
        carac.update(d.get("caracteristicas") or {})
    return fichas, imgs, carac


XCUR = {"U$S": "USD", "USD": "USD", "$": "ARS"}
fix_txt = lambda t: re.sub(r"ci\?n", "ción", re.sub(r"ni\?o", "niño", t or "")).strip()


CP1252 = {"\x95": "•", "\x96": "–", "\x97": "—", "\x91": "‘", "\x92": "’", "\x93": "“", "\x94": "”", "\x85": "…", "\xa0": " "}


def clean_desc(t):
    t = fix_txt("".join(CP1252.get(c, c) for c in (t or "")))
    t = re.sub(r"([a-záéíóúñ0-9\.\)!:])(?=[A-ZÁÉÍÓÚÑ][a-záéíóúñ])", r"\1\n", t)   # Xintel pierde los saltos de línea
    t = re.sub(r"\s*•\s*", "\n• ", t)
    return re.sub(r"\n\s*\n\s*\n+", "\n\n", "\n".join(l.strip() for l in t.splitlines())).strip()


def xnum(v):
    try:
        f = float(v or 0)
        return f if f > 0 else None
    except ValueError:
        return None


def normalize_xintel(f, photos, tags, ag):
    parts = [x.strip() for x in (f.get("in_iub_desc") or "").split(",") if x.strip()]
    prov = parts[0] if parts else ""
    city = f.get("in_loc") or (parts[1] if len(parts) > 1 else "")
    if city == "Neuquén":
        city = "Neuquén Capital"
    ops = []
    for op, pk, mk in (("Venta", "venta_precio", "venta_moneda"), ("Alquiler", "alquiler_precio", "alquiler_moneda")):
        if op in (f.get("operacion") or "") or (xnum(f.get(pk)) and op == "Alquiler"):
            ops.append({"op": op, "currency": XCUR.get(f.get(mk), f.get(mk)), "price": int(float(f[pk])) if xnum(f.get(pk)) else None})
    lat = lng = None
    try:
        lat, lng = [float(x) for x in (f.get("in_coo") or "").split(",")[:2]]
        if not lat or not lng: lat = lng = None
    except ValueError:
        pass
    toint = lambda v: int(float(v)) if xnum(v) else None
    return {
        "id": f'{ag["id"]}-{f["in_fic"]}', "source_id": f'{f.get("in_suc","")}{f["in_fic"]}',
        "agency": ag["name"], "agency_logo": ag.get("logo", ""),
        "agency_phone": ag.get("phone", ""), "agency_email": ag.get("email", ""),
        "agency_address": ag.get("address", ""), "whatsapp": ag.get("whatsapp", ""),
        "title": (f.get("in_tpi") or f.get("titulo") or "").strip(),
        "address": (f.get("direccion_completa") or "").strip(),
        "type": f.get("tipo") or "", "operations": ops,
        "province": prov, "city": city, "barrio": (f.get("in_bar") or "").strip(),
        "lat": lat, "lng": lng,
        "surface": xnum(f.get("in_sut")), "roofed": xnum(f.get("in_cub")), "total": xnum(f.get("in_sto")),
        "unit": "ha" if f.get("tipo_medida") == "HAS" or (f.get("tipo") in ("Campo", "Chacra") and (xnum(f.get("in_sto")) or 0) < 500) else "m²",
        "rooms": toint(f.get("cantidad_ambientes")), "bedrooms": toint(f.get("cantidad_dormitorios")),
        "bathrooms": toint(f.get("in_bao")), "parking": toint(f.get("in_coc")),
        "age": toint(f.get("in_ant")), "expenses": None, "condition": None, "orientation": f.get("in_ori") or None,
        "tags": [fix_txt(t) for t in tags],
        "description": clean_desc(f.get("in_obs")),
        "photos": photos,
        "public_url": (ag.get("web", "").rstrip("/") + "/" + f["amigable"]) if f.get("amigable") and ag.get("web") else "",
        "featured": f.get("in_des") == "True",
        "created": (f.get("in_fei") or "").replace(" ", "T"),
    }


# ---------- Xintel API v2 (formato "data" con paginación per_page/last_page) ----------
LOC_FIX = {"NEUQUEN": "Neuquén Capital", "Neuquén": "Neuquén Capital", "El Chocón": "Villa El Chocón",
           "VILLA EL CHOCON": "Villa El Chocón", "SAN RAFAEL": "San Rafael"}


def tcase(t):
    t = (t or "").strip()
    return t.title() if t.isupper() else t


def load_xintel2(paths):
    out, seen = [], set()
    for p in paths:
        for f in json.load(open(p, encoding="utf-8"))["data"]:
            if f["id"] not in seen:
                seen.add(f["id"]); out.append(f)
    return out


def fetch_xintel2(url):
    """url = endpoint de la API v2 con la clave; recorre next_page_url hasta el final."""
    out = []
    while url:
        with urllib.request.urlopen(url, timeout=60) as r:
            d = json.load(r)
        out += d["data"]; url = d.get("next_page_url")
    return out


def normalize_xintel2(f, ag):
    D, V, U, S = f.get("data") or {}, f.get("valores") or {}, f.get("ubicacion") or {}, f.get("superficies") or {}
    parts = [x.strip() for x in (U.get("descripcion") or "").split(",") if x.strip()]
    loc = (U.get("localidad") or "").strip()
    city = LOC_FIX.get(loc, tcase(loc)) or (parts[1] if len(parts) > 1 else "")
    barrio = tcase(U.get("barrio")) or (parts[2] if len(parts) > 2 and parts[2] != loc else "")
    if barrio and barrio.lower() == (loc or "").lower():
        barrio = ""
    cur = lambda sym: {"U$S": "USD", "USD": "USD", "ARS": "ARS", "$": "ARS"}.get(sym, sym)
    op = D.get("operacion") or ""
    ops = []
    show = V.get("mostrar_precio", True)
    if op.startswith("Venta") or V.get("venta"):
        if op.startswith("Venta"):
            ops.append({"op": "Venta", "currency": cur(V.get("moneda_venta_simbolo")), "price": V.get("venta") or None if show else None})
    if op.startswith("Alquiler"):
        ops.append({"op": "Alquiler", "currency": cur(V.get("moneda_alquiler_simbolo")), "price": V.get("alquiler") or None if show else None})
    lat = lng = None
    try:
        lat, lng = [float(x) for x in (U.get("coordenadas") or "").split(",")[:2]]
        if not lat or not lng: lat = lng = None
    except ValueError:
        pass
    toint = lambda v: int(float(v)) if xnum(v) else None
    amb = D.get("ambientes") or {}
    unit = {"HAS": "ha"}.get(S.get("unidad_medida"), "m²")
    if D.get("tipologia") in ("Campo", "Chacra") and not S.get("unidad_medida") and (xnum(S.get("total")) or 0) < 500:
        unit = "ha"
    exp = xnum(V.get("expensas"))
    return {
        "id": f'{ag["id"]}-{f["id"]}', "source_id": f'{f.get("sucursal","")}{f["id"]}',
        "agency": ag["name"], "agency_logo": ag.get("logo", ""),
        "agency_phone": ag.get("phone", ""), "agency_email": ag.get("email", ""),
        "agency_address": ag.get("address", ""), "whatsapp": ag.get("whatsapp", ""),
        "title": (D.get("titulo") or "").strip(), "address": (U.get("direccion") or "").strip(),
        "type": D.get("tipologia") or "", "operations": ops, "temporary": op == "Alquiler temporario",
        "province": parts[0] if parts else "", "city": city, "barrio": barrio,
        "lat": lat, "lng": lng,
        "surface": None, "roofed": xnum(S.get("cubierta")), "total": xnum(S.get("total")), "unit": unit,
        "rooms": toint(amb.get("ambientes")), "bedrooms": toint(amb.get("dormitorios")),
        "bathrooms": toint(D.get("banios")), "parking": toint(D.get("cocheras")),
        "age": toint(D.get("antiguedad")), "expenses": int(exp) if exp else None,
        "condition": tcase(D.get("estado")) or None, "orientation": tcase(D.get("orientacion")) or None,
        "tags": [fix_txt(t) for t in f.get("caracteristicas") or []],
        "description": clean_desc(f.get("observaciones_plain_text")),
        "photos": f.get("imagenes") or [],
        "public_url": (ag.get("web", "").rstrip("/") + "/" + f["amigable_url"]) if f.get("amigable_url") and ag.get("web") else "",
        "featured": D.get("destacado") == "True", "reserved": D.get("reservada") == "True",
        "created": (D.get("fecha_ingreso") or "").replace(" ", "T"),
    }


def place(loc):
    """full_location 'Argentina | Neuquen | Confluencia | Plottier' -> (provincia, localidad, barrio)."""
    parts = [p.strip() for p in (loc or {}).get("full_location", "").split("|") if p.strip()]
    prov = fix(parts[1]) if len(parts) > 1 else ""
    rest = parts[2:]
    if prov == "Neuquén" and rest and rest[0] == "Capital":
        return prov, "Neuquén Capital", fix(rest[1]) if len(rest) > 1 else ""
    if prov == "Neuquén" and rest[:2] == ["Confluencia", "Neuquen"]:
        return prov, "Neuquén Capital", fix(rest[2]) if len(rest) > 2 else ""
    if len(rest) >= 2:          # departamento | localidad [| barrio]
        return prov, fix(rest[1]), fix(rest[2]) if len(rest) > 2 else ""
    return prov, fix(rest[0]) if rest else "", ""


def whatsapp(b):
    digits = lambda s: re.sub(r"\D", "", s or "")
    for cc, area, num in ((b.get("alternative_phone_country_code"), b.get("alternative_phone_area"), b.get("alternative_phone")),
                          (b.get("phone_country_code"), b.get("phone_area"), b.get("phone"))):
        area, num = digits(area).lstrip("0"), digits(num)
        if num.startswith("15"):
            num = num[2:]
        if area and len(num) >= 10 and num.startswith(area):
            num = num[len(area):]
        if area and num:
            return "549" + area + num
    return ""


def num(v):
    try:
        f = float(v or 0)
        return f if f > 0 else None
    except ValueError:
        return None


def coord(v):
    try:
        f = float(v)
        return f if f != 0 else None
    except (TypeError, ValueError):
        return None


def normalize(p, agency):
    b = p.get("branch") or {}
    prov, city, barrio = place(p.get("location"))
    photos = sorted(p.get("photos") or [], key=lambda f: (not f.get("is_front_cover"), f.get("order", 0)))
    ops = []
    for op in p.get("operations") or []:
        for pr in op.get("prices") or []:
            ops.append({"op": op["operation_type"], "currency": pr["currency"],
                        "price": pr["price"] if p.get("web_price", True) else None})
    desc = re.sub(r"\n\s*\n\s*\n+", "\n\n", "\n".join(l.strip() for l in html.unescape(p.get("description") or "").splitlines())).strip()
    return {
        "id": f'{agency["id"]}-{p["id"]}',
        "source_id": p["id"],
        "agency": agency["name"],
        "agency_logo": b.get("logo") or agency.get("logo", ""),
        "agency_phone": f'({b.get("phone_area","")}) {b.get("phone","")}'.strip(),
        "agency_email": b.get("email", ""),
        "agency_address": b.get("address", ""),
        "whatsapp": whatsapp(b),
        "title": (p.get("publication_title") or p.get("fake_address") or "").strip(),
        "address": (p.get("fake_address") or "").strip(),
        "type": p["type"]["name"],
        "operations": ops,
        "province": prov, "city": city, "barrio": barrio,
        "lat": coord(p.get("geo_lat")), "lng": coord(p.get("geo_long")),
        "unit": "ha" if (p.get("surface_measurement") or "").upper() in ("HA", "HAS") else "m²",
        "surface": num(p.get("surface")), "roofed": num(p.get("roofed_surface")),
        "total": num(p.get("total_surface")),
        "rooms": p.get("room_amount") or None, "bedrooms": p.get("suite_amount") or None,
        "bathrooms": p.get("bathroom_amount") or None, "parking": p.get("parking_lot_amount") or None,
        "age": p.get("age"), "expenses": p.get("expenses") or None,
        "condition": p.get("property_condition") if p.get("property_condition") not in (None, "---") else None,
        "orientation": p.get("orientation"),
        "tags": [t["name"] for t in p.get("tags") or []],
        "description": desc,
        "photos": [f["image"] for f in photos],
        "public_url": p.get("public_url", ""),
        "featured": bool(p.get("is_starred_on_web")),
        "created": p.get("created_at", ""),
    }


def secret(ag, field):
    """Valor directo del config o, si no está, de la variable de entorno indicada en <field>_env (secretos de GitHub)."""
    if ag.get(field):
        return ag[field]
    env = ag.get(field + "_env")
    val = os.environ.get(env, "") if env else ""
    if not val:
        raise RuntimeError(f"falta el dato {field} (variable {env})")
    return val


def main(cfg_path, out_path):
    cfg = json.load(open(cfg_path, encoding="utf-8"))
    try:   # datos de la corrida anterior: si una inmobiliaria falla hoy, se mantienen sus propiedades de ayer
        prev = json.load(open(out_path, encoding="utf-8"))["properties"]
    except Exception:
        prev = []
    props, report, failed = [], [], False
    for ag in cfg["agencies"]:
        try:
            if ag.get("crm") == "xintel2":
                raw = load_xintel2(ag["files"]) if ag.get("files") else fetch_xintel2(secret(ag, "url"))
                raw = [f for f in raw if (f.get("data") or {}).get("publica_en_internet", True)
                       and (f.get("data") or {}).get("suspendida") != "True"]
                new = [normalize_xintel2(f, ag) for f in raw]
            elif ag.get("crm") == "xintel":
                fichas, imgs, carac = load_xintel_files(ag["files"]) if ag.get("files") else fetch_xintel(ag["inm"], secret(ag, "key"))
                raw = [(f, im) for f, im in zip(fichas, imgs) if f.get("eliminado", "0") == "0"]
                new = [normalize_xintel(f, im, carac.get(f["in_fic"], []), ag) for f, im in raw]
            else:
                raw = json.load(open(ag["file"], encoding="utf-8"))["objects"] if ag.get("file") else fetch_tokko(secret(ag, "key"))
                raw = [p for p in raw if p.get("status") == 2]   # solo disponibles
                new = [normalize(p, ag) for p in raw]
            props += new
            report.append(f'OK    {ag["name"]}: {len(new)} propiedades')
        except Exception as e:      # si una falla, no se cae el resto
            old = [p for p in prev if p.get("agency") == ag["name"]]
            props += old
            failed = True
            report.append(f'ERROR {ag["name"]}: {e} (se mantienen {len(old)} propiedades de la última actualización)')
    json.dump({"updated": datetime.now(timezone.utc).isoformat(timespec="minutes"),
               "properties": props}, open(out_path, "w", encoding="utf-8"), ensure_ascii=False)
    print("\n".join(report))
    print(f"Total: {len(props)} propiedades")
    return failed


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
