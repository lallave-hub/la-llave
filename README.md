# La Llave – Hub Inmobiliario

Sitio que reúne las propiedades de las inmobiliarias del grupo. Se actualiza solo todos los días a las 6:17 (hora de Argentina) leyendo Tokko y Xintel.

## Cómo funciona

- `scripts/sync.py` trae las propiedades de cada inmobiliaria (Tokko / Xintel) y las guarda en `data/properties.json`.
- `scripts/build.py` arma la página `index.html` con esos datos y el diseño de `site/template.html`.
- `.github/workflows/actualizar.yml` corre los dos scripts todos los días y publica el resultado.
- Las propiedades que una inmobiliaria da de baja en su CRM desaparecen del sitio en la siguiente actualización.
- Si una inmobiliaria falla un día (clave vencida, CRM caído), se mantienen sus propiedades del día anterior y el resto se actualiza igual.

## Claves (secretos)

Las claves de API **no** están en el código: se cargan en *Settings → Secrets and variables → Actions*.

| Secreto | Inmobiliaria |
|---|---|
| `TOKKO_GRAN_VALLE` | Gran Valle Propiedades |
| `TOKKO_FLORENCIA_ALONSO` | Florencia Alonso |
| `TOKKO_FOCACCIA` | Focaccia |
| `TOKKO_JONSSON` | Jonsson |
| `TOKKO_FABAL` | Fabal |
| `XINTEL_MARCECA_URL` | Marceca (URL completa de la API v2 de Xintel, con la clave) |

## Sumar una inmobiliaria nueva

1. Agregar una línea en `config.json`, por ejemplo:
   `{"id": "xyz", "name": "Nombre Inmobiliaria", "crm": "tokko", "key_env": "TOKKO_NOMBRE"}`
2. Crear el secreto `TOKKO_NOMBRE` con su clave.
3. Agregar la misma variable en el bloque `env:` del archivo `.github/workflows/actualizar.yml`.
4. Para su tarjeta (logo, martillero, foto, WhatsApp), editar la lista `AGENCIES` en `site/template.html`.

## Actualizar a mano

Pestaña *Actions → Actualizar propiedades → Run workflow*.
