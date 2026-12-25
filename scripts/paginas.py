#!/usr/bin/env python3
"""Genera las páginas estáticas de Urgencias Kast.

    python scripts/paginas.py          páginas por proyecto, índice de fichas, feed y mapa del sitio
    python scripts/paginas.py --sitio  además, todas las páginas a partir de fuente/

Las páginas por proyecto (p/BOLETIN.html) llevan su propio título y descripción, para que
el enlace se vea bien al compartirlo. El contenido lo dibuja assets/app.js con los datos.
data/feed.json resume el sitio para que otros sitios de Lo Común lo muestren.
"""
import datetime as dt
import glob
import hashlib
import html
import json
import math
import os
import re
import sys
import unicodedata
from zoneinfo import ZoneInfo

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITIO = 'https://urgenciaskast.cl'
LOCOMUN = 'https://locomun.cl'
# Aviso para los boletines citados que no tienen datos oficiales (mismo texto en assets/app.js).
AVISO_CAUSAS = 'Puede deberse a una errata en el número de la citación o a que el proyecto aún no figura en las fuentes oficiales.'
AVISO_CORRECCION = 'Si se corrige, esta fila se actualiza.'
AVISO_SIN_DATOS = AVISO_CAUSAS + ' ' + AVISO_CORRECCION
AVISO_PROPONE_UNO = 'Por la materia citada, podría corresponder al proyecto'
AVISO_PROPONE_VARIOS = 'Por la materia citada, podría corresponder a uno de estos proyectos:'
AVISO_YA_CITADO = '(ya figura en esta citación)'
AVISO_Y_OTROS = 'y otros'
ERRATA_MINIMO = 0.5    # fracción mínima de la materia citada que explica el título del candidato (cada palabra pesa más cuanto menos títulos la usan)
ERRATA_MAXIMO = 3      # candidatos que se muestran en la fila


def hoy_chile():
    """Fecha de hoy en Chile: el servidor de GitHub trabaja en UTC y pasadas las 21:00 ya es «mañana» allá."""
    return dt.datetime.now(ZoneInfo('America/Santiago')).date()


def ruta(*p):
    return os.path.join(RAIZ, *p)


# Enlace de pago de «Invítanos a un café»: se configura en assets/config.js.
with open(ruta('assets', 'config.js'), encoding='utf-8') as _f:
    APORTE = re.search(r"donacionUrl: '(https://[^']+)'", _f.read()).group(1)


def leer_json(r, defecto=None):
    try:
        with open(r, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return defecto


def escribir(r, texto):
    os.makedirs(os.path.dirname(r), exist_ok=True)
    with open(r, 'w', encoding='utf-8') as f:
        f.write(texto)


def esc(s):
    return html.escape(str(s or ''), quote=True)


def version():
    h = hashlib.sha1()
    for a in ('assets/estilo.css', 'assets/app.js', 'assets/config.js', 'assets/glosario.js', 'assets/analitica.js'):
        try:
            with open(ruta(a), 'rb') as f:
                h.update(f.read())
        except OSError:
            pass
    return h.hexdigest()[:8]


SIMBOLO = ('<svg viewBox="0 0 48 48" aria-hidden="true"><polyline points="5,41 15,35 23,19 33,25 43,6" fill="none" '
           'stroke="#f6f0e2" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>'
           '<circle cx="5" cy="41" r="3.6" fill="#f6f0e2"/><circle cx="15" cy="35" r="3.6" fill="#f6f0e2"/>'
           '<circle cx="23" cy="19" r="3.6" fill="#f6f0e2"/><circle cx="33" cy="25" r="3.6" fill="#f6f0e2"/>'
           '<circle cx="43" cy="6" r="4.6" fill="#f2b42a"/></svg>')

NAV = [('agenda', 'agenda.html', 'Agenda'), ('urgencias', '#urgencias', 'Urgencias'),
       ('analisis', 'analisis.html', 'Prueba pública'), ('como-leer', 'como-leer.html', 'Cómo leer'),
       ('glosario', 'glosario.html', 'Glosario')]


def layout(cuerpo, *, base, titulo, descripcion, pagina, nav='', ruta_url='', og_tipo='website', og_titulo=None,
           attr_body='', v='', extra_head=''):
    menu = ''.join(f'<a href="{base if href.startswith('#') is False else (base or './')}{href}"{" aria-current=\"page\"" if clave == nav else ""}>{texto}</a>' for clave, href, texto in NAV)
    menu += f'<a class="destacado" href="{base}asesoria.html"{" aria-current=\"page\"" if nav == "asesoria" else ""}>Asesoría</a>'
    return f'''<!doctype html>
<html lang="es" data-base="{base}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{esc(titulo)}</title>
<meta name="description" content="{esc(descripcion)}">
<link rel="canonical" href="{SITIO}/{ruta_url}">
<meta property="og:site_name" content="Urgencias Kast">
<meta property="og:title" content="{esc(og_titulo or titulo)}">
<meta property="og:description" content="{esc(descripcion)}">
<meta property="og:type" content="{og_tipo}">
<meta property="og:url" content="{SITIO}/{ruta_url}">
<meta property="og:image" content="{SITIO}/assets/compartir.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:locale" content="es_CL">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(og_titulo or titulo)}">
<meta name="twitter:description" content="{esc(descripcion)}">
<meta name="twitter:image" content="{SITIO}/assets/compartir.png">
<meta name="robots" content="index, follow, max-image-preview:large">
{extra_head}<meta name="theme-color" content="#e4def7">
<script>document.documentElement.classList.add('con-js')</script>
<link rel="icon" href="{base}favicon.ico" sizes="48x48">
<link rel="icon" href="{base}assets/simbolo.svg" type="image/svg+xml">
<link rel="icon" type="image/png" sizes="96x96" href="{base}assets/icono-96.png">
<link rel="icon" type="image/png" sizes="192x192" href="{base}assets/icono-192.png">
<link rel="apple-touch-icon" href="{base}assets/apple-touch-icon.png">
<link rel="manifest" href="{base}site.webmanifest">
<link rel="preload" href="{base}assets/fonts/instrument-serif-latin-400-normal.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="{base}assets/fonts/figtree-latin-wght-normal.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="{base}assets/estilo.css?v={v}">
<script src="{base}assets/config.js?v={v}"></script>
<script src="{base}assets/glosario.js?v={v}"></script>
<script src="{base}assets/app.js?v={v}" defer></script>
<script src="{base}assets/analitica.js?v={v}" defer></script>
</head>
<body data-pagina="{pagina}"{attr_body}>
<a class="saltar" href="#contenido">Ir al contenido</a>
<header class="cabecera">
  <div class="envoltura">
    <div class="marca"><a class="marca-logo" href="{base or './'}" aria-label="Urgencias Kast, inicio">{SIMBOLO}</a><span class="marca-textos"><a class="marca-nombre" href="{base or './'}">Urgencias Kast</a><a class="marca-firma" href="{LOCOMUN}" target="_blank" rel="noopener" title="Ir a locomun.cl (se abre en otra pestaña)">Una producción de Lo Común<span class="firma-larga"> · Laboratorio Político y Estratégico</span></a></span></div>
    <button type="button" class="abre-menu" aria-expanded="false" aria-controls="menu" data-abre>Menú</button>
    <nav class="menu" id="menu" aria-label="Principal">{menu}</nav>
  </div>
</header>
<main id="contenido">
{cuerpo}
</main>
<footer class="pie">
  <div class="envoltura">
    <div class="firma-pie">{SIMBOLO}<div><p><b>Urgencias Kast</b> es una producción pública de Lo Común: Laboratorio de Relato y Producción Narrativa.</p><p>No recibe financiamiento de actores políticos. Se sostiene con aportes voluntarios.</p><p>Contenido bajo licencia <a href="https://creativecommons.org/licenses/by-sa/4.0/deed.es" rel="license">CC BY-SA 4.0</a>.</p></div></div>
    <nav aria-label="El sitio"><strong>El sitio</strong><a href="{base}agenda.html">Agenda de dos semanas</a><a href="{base or './'}#urgencias">Proyectos con urgencia</a><a href="{base}como-leer.html">Cómo leer Urgencias Kast</a><a href="{base}glosario.html">Glosario</a></nav>
    <nav aria-label="Lo Común"><strong>Lo Común</strong><a href="{base}asesoria.html">Asesoría</a><a href="{base}analisis.html">Prueba pública</a><a href="{base}aportar.html">Aportar</a><a href="{APORTE}" target="_blank" rel="noopener">Invítanos a un café</a><a href="{LOCOMUN}" rel="noopener">Sitio de Lo Común</a></nav>
    <div><strong>Datos y contacto</strong><a href="{base}data/urgencias.json">Urgencias (JSON)</a><a href="{base}data/agenda.json">Agenda (JSON)</a><a href="{base}privacidad.html">Privacidad y datos personales</a><p>Correcciones y contacto: <b data-correo></b></p></div>
  </div>
</footer>
</body>
</html>
'''


# ---------- SEO y contenido prerenderizado ----------
# La tabla de proyectos y la agenda las dibuja assets/app.js con los datos. Para que buscadores y agentes de IA,
# que no ejecutan JavaScript, vean esos listados, aquí se incluye una versión simple en el HTML inicial, que app.js
# reemplaza al cargar. Las fichas no se rehacen aquí: scripts/prerender.mjs escribe lo mismo que dibuja app.js.
MESES_L = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre']
DIAS_L = ['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo']
ORG_LC = {'@type': 'Organization', '@id': f'{LOCOMUN}/#organizacion', 'name': 'Lo Común', 'url': f'{LOCOMUN}/',
          'logo': {'@type': 'ImageObject', 'url': f'{LOCOMUN}/img/marca/icono-512.png', 'width': 512, 'height': 512}}
CORREO = 'contacto@locomun.cl'


def fecha_larga(iso, dia=False):
    try:
        d = dt.date.fromisoformat(str(iso)[:10])
    except ValueError:
        return ''
    return (DIAS_L[d.weekday()].capitalize() + ' ' if dia else '') + f'{d.day} de {MESES_L[d.month - 1]}' + ('' if dia else f' de {d.year}')


def jsonld(dato):
    return '<script type="application/ld+json">' + json.dumps(dato, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c') + '</script>\n'


def ld_sitio(descripcion):
    return jsonld({'@context': 'https://schema.org', '@graph': [
        {'@type': 'WebSite', '@id': f'{SITIO}/#sitio', 'url': f'{SITIO}/', 'name': 'Urgencias Kast', 'description': descripcion,
         'inLanguage': 'es-CL', 'image': f'{SITIO}/assets/compartir.png', 'publisher': {'@id': ORG_LC['@id']}},
        dict(ORG_LC, **{'email': CORREO, 'areaServed': {'@type': 'Country', 'name': 'Chile'}}),
    ] + ld_datos()})


# Archivos de datos públicos, descritos como conjuntos de datos (schema.org/Dataset).
DATOS_PUBLICOS = [
    ('urgencias', 'Urgencias de proyectos de ley', 'Proyectos con urgencia del Ejecutivo en el Congreso Nacional de Chile, con etapas, trámites y renovaciones.'),
    ('agenda', 'Agenda legislativa de dos semanas', 'Citaciones de comisiones del Senado y de la Cámara de Diputadas y Diputados para las próximas dos semanas.'),
    ('feed', 'Resumen diario de Urgencias Kast', 'Cifras del día, próximos plazos de urgencias y fichas recientes.'),
]


def ld_datos():
    fuentes = leer_json(ruta('data', 'urgencias.json'), {}).get('fuentes') or []
    salida = []
    for nombre, titulo, desc in DATOS_PUBLICOS:
        url = f'{SITIO}/data/{nombre}.json'
        salida.append({'@type': 'Dataset', '@id': url, 'name': titulo, 'description': desc, 'url': url,
                       'inLanguage': 'es-CL', 'license': 'https://creativecommons.org/licenses/by-sa/4.0/',
                       'isAccessibleForFree': True, 'creator': {'@id': ORG_LC['@id']},
                       'spatialCoverage': {'@type': 'Place', 'name': 'Chile'},
                       **({'isBasedOn': fuentes} if fuentes and nombre == 'urgencias' else {}),
                       'distribution': [{'@type': 'DataDownload', 'encodingFormat': 'application/json', 'contentUrl': url}]})
    return salida


def ld_articulo(titulo, descripcion, url, publicado, modificado=None, autor=None, migas=None):
    d = {'@context': 'https://schema.org', '@type': 'Article', 'headline': titulo, 'description': descripcion, 'inLanguage': 'es-CL',
         'mainEntityOfPage': {'@type': 'WebPage', '@id': url}, 'image': f'{SITIO}/assets/compartir.png',
         'author': {'@type': 'Person', 'name': autor} if autor else {'@id': ORG_LC['@id']},
         'publisher': {'@id': ORG_LC['@id'], '@type': 'Organization', 'name': 'Lo Común', 'url': f'{LOCOMUN}/'},
         'isPartOf': {'@id': f'{SITIO}/#sitio'}}
    if publicado:
        d['datePublished'] = publicado
        d['dateModified'] = modificado or publicado
    return jsonld([d, ld_migas(migas)] if migas else d)


def titulo_corto(t, n=60):
    """Primera oración del título, recortada para que el buscador la muestre completa."""
    t = re.sub(r'\s+', ' ', str(t or '')).strip()
    primera = re.split(r'(?<=[a-záéíóúñ0-9])\.\s', t, maxsplit=1)[0].rstrip('.')
    return primera if len(primera) <= n else recortar(primera, n)


SUFIJO_TITULO = ' · Urgencias Kast'
LIMITE_TITULO = 60


PALABRAS_VACIAS = {'a', 'al', 'con', 'de', 'del', 'el', 'en', 'la', 'las', 'lo', 'los', 'o', 'para', 'por', 'que', 'se', 'sin', 'su', 'sus', 'un', 'una', 'y', 'e', 'u'}


def tema_de_ficha(f, p):
    """Tema de una ficha: primera frase de busqueda_prensa si existe; si no, la frase de síntesis; si no, el título oficial."""
    bp = (f or {}).get('busqueda_prensa')
    if isinstance(bp, str):
        bp = [bp]
    if bp and str(bp[0]).strip():
        return re.sub(r'\s+', ' ', str(bp[0])).strip().rstrip('.'), 'busqueda_prensa'
    sint = re.sub(r'\s+', ' ', str((f or {}).get('sintesis') or '')).strip()
    if sint:
        return re.split(r'(?<=[a-záéíóúñ0-9])[.,;:]\s', sint, maxsplit=1)[0].rstrip('.,;:'), 'sintesis'
    t = re.sub(r'\s+', ' ', str((p or {}).get('titulo') or '')).strip()
    return re.split(r'(?<=[a-záéíóúñ0-9])\.\s', t, maxsplit=1)[0].rstrip('.'), 'titulo oficial'


def corte_palabra(t, n):
    """Corta en un límite de palabra, sin puntos suspensivos y sin terminar en artículo o preposición."""
    if len(t) > n:
        t = t[:n + 1].rsplit(' ', 1)[0]
    pal = t.rstrip(' ,;:').split(' ')
    while len(pal) > 1 and pal[-1].lower() in PALABRAS_VACIAS:
        pal.pop()
    return ' '.join(pal)


def titulo_ficha(b, f, p):
    """Boletín N: tema · Urgencias Kast, con un máximo de 60 caracteres (el sufijo solo se agrega si el tema completo cabe con él)."""
    tema, _ = tema_de_ficha(f, p)
    if not tema:
        return f'Boletín {b}{SUFIJO_TITULO}'
    ini = f'Boletín {b}: '
    con = LIMITE_TITULO - len(ini) - len(SUFIJO_TITULO)
    if len(tema) <= con:
        return ini + tema + SUFIJO_TITULO
    return ini + corte_palabra(tema, LIMITE_TITULO - len(ini))


def descripcion_ficha(sintesis):
    """Frase de síntesis cortada en un límite de palabra, de 140 a 160 caracteres cuando es posible."""
    s = re.sub(r'\s+', ' ', str(sintesis or '')).strip()
    if len(s) <= 160:
        return s
    m = re.match(r'(.{139,159}?[.!?])(?=\s)', s)
    if m:
        return m.group(1)
    return corte_palabra(s, 159) + '…'


def tiene_pagina(b, urg, ag, idx):
    """Hay página de proyecto si se conocen sus datos oficiales o tiene ficha (lo mismo que construir_fichas)."""
    return b in idx or b in (ag.get('proyectos') or {}) or any(x['boletin'] == b for x in urg.get('proyectos', []))


# Palabras de las citaciones que no identifican la materia.
PALABRAS_DE_CITACION = {_r[:6] for _r in ('continuar', 'discusion', 'general', 'particular', 'proyecto', 'proyectos', 'refundidos',
                                      'relativos', 'relativo', 'relativa', 'boletin', 'boletines', 'sesion', 'votacion',
                                      'tratar', 'seguir', 'conocer', 'analizar', 'iniciar', 'proseguir', 'mocion', 'mensaje')}


def _raices(texto):
    """Raíces (primeras seis letras, sin tildes) de las palabras de cinco letras o más de un texto."""
    t = unicodedata.normalize('NFD', str(texto or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return {w[:6] for w in re.findall(r'[a-z]{5,}', t)}


def candidatos_errata(b, urg, ag, idx):
    """Proyectos con página cuya materia coincide con la que cita la citación del boletín b, que no tiene datos oficiales.

    No usa el número: puede estar mal escrito en cualquiera de sus cifras. Compara las palabras distintivas del título
    del candidato con la materia de las sesiones que citan a b. Incluye a los boletines ya citados en esas mismas
    sesiones, porque el número equivocado puede ser un error de uno de ellos. Devuelve hasta ERRATA_MAXIMO candidatos,
    del que más coincide al que menos, y cuántos más había."""
    sesiones = [x for x in (ag.get('sesiones') or []) if b in (x.get('boletines') or [])]
    if not sesiones:
        return {'candidatos': [], 'mas': 0}
    # Solo la descripción de la materia (primer párrafo): los siguientes listan invitados y otros asuntos.
    materia = ' '.join((x.get('materias') or [''])[0] for x in sesiones)
    materia = re.sub(r'\d{3,6}-\d{2}', ' ', materia)
    citados = {c for x in sesiones for c in (x.get('boletines') or [])}
    camaras = {x.get('camara') for x in sesiones}
    ficha = {}
    for x in urg.get('proyectos', []):
        ficha[x['boletin']] = (x.get('titulo') or '', x.get('camara_actual') or '')
    for k, v in (ag.get('proyectos') or {}).items():
        ficha.setdefault(k, (v.get('titulo') or '', ''))
    for k in idx:
        ficha.setdefault(k, ('', ''))
    textos = {k: (t or (idx.get(k) or {}).get('sintesis', ''), cam) for k, (t, cam) in ficha.items()}  # solo el título oficial
    raices = {k: _raices(t) for k, (t, _) in textos.items()}
    frecuencia = {}
    for r in raices.values():
        for w in r:
            frecuencia[w] = frecuencia.get(w, 0) + 1
    total = max(1, len(raices))
    en_materia = _raices(materia) - PALABRAS_DE_CITACION
    def pesar(w):
        return math.log(total / frecuencia.get(w, 1))
    if len(en_materia) < 3:  # materia demasiado corta (por ejemplo, «tabla de la sesión»): no hay con qué comparar
        return {'candidatos': [], 'mas': 0}
    de_materia = sum(pesar(w) for w in en_materia)
    puntaje = []
    for k, r in raices.items():
        if k == b or not de_materia:
            continue
        comunes = [w for w in r if w in en_materia]
        cobertura = sum(pesar(w) for w in comunes) / de_materia
        if len(comunes) >= 3 and cobertura >= ERRATA_MINIMO:
            puntaje.append((-round(cobertura, 3), 0 if textos[k][1] in camaras else 1, k))
    puntaje.sort()
    cand = [{'boletin': k, 'titulo': recortar(nombre_proyecto(k, urg, ag, idx), 90), 'ya_citado': k in citados}
            for _, _, k in puntaje[:ERRATA_MAXIMO]]
    return {'candidatos': cand, 'mas': max(0, len(puntaje) - ERRATA_MAXIMO)}


def aviso_html(b, urg, ag, idx):
    """Aviso de una fila con un boletín sin datos oficiales, con enlaces a los proyectos que podrían corresponder."""
    r = candidatos_errata(b, urg, ag, idx)
    c = r['candidatos']
    if not c:
        return esc(AVISO_SIN_DATOS)
    lista = '; '.join(f'<a href="{{{{BASE}}}}p/{esc(x["boletin"])}.html">{esc(x["boletin"])}</a>, «{esc(x["titulo"])}»'
                      + (f' {esc(AVISO_YA_CITADO)}' if x['ya_citado'] else '') for x in c)
    if r['mas']:
        lista += f'; {esc(AVISO_Y_OTROS)}'
    propone = AVISO_PROPONE_UNO if len(c) == 1 and not r['mas'] else AVISO_PROPONE_VARIOS
    return f'{esc(AVISO_CAUSAS)} {esc(propone)} {lista}. {esc(AVISO_CORRECCION)}'


def construir_erratas(urg, ag, idx):
    """data/erratas_citacion.json: para cada boletín citado sin datos oficiales, los proyectos que podrían corresponder
    (lo lee assets/app.js; las tablas estáticas usan la misma función)."""
    salida = {}
    citados = {c for x in (ag.get('sesiones') or []) for c in (x.get('boletines') or [])}
    for b in sorted(citados):
        if not tiene_pagina(b, urg, ag, idx):
            salida[b] = candidatos_errata(b, urg, ag, idx)
    escribir(ruta('data', 'erratas_citacion.json'),
             json.dumps({'descripcion': 'Boletines citados sin datos oficiales y proyectos que podrían corresponder según la materia citada.',
                         'boletines': salida}, ensure_ascii=False, indent=1) + '\n')


def relacionados(b, urg, ag, idx, F, pub):
    """Bloque visible bajo la ficha: otros proyectos de la misma comisión y fechas de publicación y actualización."""
    organos = {}
    for x in (ag.get('sesiones') or []):
        if x.get('estado') != 'sin efecto' and b in (x.get('boletines') or []):
            organos.setdefault(x.get('organo') or '', []).extend(x['boletines'])
    otros, titulo = [], 'Otros proyectos en la misma comisión'
    for org, bs in organos.items():
        for o in bs:
            if o != b and o not in otros and tiene_pagina(o, urg, ag, idx):
                otros.append(o)
    if not otros:
        etapa = next((x.get('etapa') for x in urg.get('proyectos', []) if x['boletin'] == b), None)
        if etapa:
            otros = [x['boletin'] for x in urg.get('proyectos', []) if x.get('etapa') == etapa and x['boletin'] != b and x['boletin'] in idx]
            titulo = 'Otros proyectos en la misma etapa de tramitación'
    otros.sort(key=lambda o: (o not in idx, o))
    lista = ''.join(f'<li><a href="{esc(o)}.html">{esc(recortar(nombre_proyecto(o, urg, ag, idx), 150))}</a> <small>Boletín {esc(o)}</small></li>' for o in otros[:5])
    fechas = [f'Ficha publicada el {fecha_larga(pub)}.' if pub else '',
              f'Fuentes consultadas el {fecha_larga((F or {}).get("consultado"))}.' if (F or {}).get('consultado') else '',
              f'Datos oficiales de urgencias y tramitación actualizados el {fecha_larga(leido_a_mano(b, urg, ag) or senado_atrasado(urg) or urg.get("actualizado"))}.' if urg.get('actualizado') else '']
    return ('<div class="envoltura ficha-pie"><section aria-labelledby="h-rel"><div>'
            + (f'<h2 id="h-rel">{titulo}</h2><ul class="relacionados">{lista}</ul>' if lista else '')
            + '<p class="nota">' + ' '.join(x for x in fechas if x) + f' Las correcciones se publican con fecha: escriba a <b>{CORREO}</b> indicando el boletín. '
            '<a href="../agenda.html">Ver la agenda de dos semanas</a>.</p></div></section></div>')


def ld_migas(items):
    return {'@context': 'https://schema.org', '@type': 'BreadcrumbList',
            'itemListElement': [{'@type': 'ListItem', 'position': i + 1, 'name': n, 'item': u} for i, (n, u) in enumerate(items)]}


def nombre_proyecto(b, urg, ag, idx):
    f = idx.get(b) or {}
    if f.get('sintesis'):
        return f['sintesis']
    pr = next((x for x in urg.get('proyectos', []) if x['boletin'] == b), None) or (ag.get('proyectos') or {}).get(b) or {}
    return pr.get('titulo') or f'Boletín {b}'


def senado_atrasado(urg):
    """Fecha de la última lectura completa del Senado si tiene más de un día; vacío si está al día."""
    al = str(urg.get('senado_al') or '')[:10]
    return al if al and (hoy_chile() - dt.date.fromisoformat(al)).days > 1 else ''


def leido_a_mano(b, urg, ag):
    """Fecha en que el equipo copió los datos de este proyecto desde la página del Senado; vacío si no es el caso."""
    p = next((x for x in urg.get('proyectos', []) if x['boletin'] == b), None) or (ag.get('proyectos') or {}).get(b) or {}
    return p.get('leido_a_mano', '')[:10]


def aviso_senado(urg, copiado=''):
    al = senado_atrasado(urg)
    if not al:
        return ''
    if copiado:
        return ('<div class="envoltura"><div class="aviso-piloto aviso-senado" role="note"><p class="eyebrow">Datos del Senado copiados a mano</p>'
                f'<p>El equipo de Lo Común copió los datos de este proyecto desde la página del Senado el {fecha_larga(copiado)}, porque su servidor no '
                'entrega la información a las consultas automáticas de este sitio. Lo ocurrido después de esa fecha puede faltar.</p></div></div>')
    return ('<div class="envoltura"><div class="aviso-piloto aviso-senado" role="note"><p class="eyebrow">Datos del Senado sin actualizar</p>'
            f'<p>La última lectura completa de los datos del Senado es del {fecha_larga(al)}. Desde entonces, su servidor no entrega la información a las '
            'consultas automáticas de este sitio. Las urgencias, los plazos, la tramitación y las citaciones que aquí aparecen pueden estar '
            'desactualizados, y pueden faltar proyectos con urgencia vigente. Por eso, las cifras de urgencias pueden aparecer en cero aunque haya urgencias en curso.</p>'
            + (f'<p>Mientras tanto, el equipo de Lo Común copia a mano los datos de algunos proyectos desde la página del Senado ({urg["cargados_a_mano"]} hasta ahora). '
               'La página de cada proyecto indica la fecha de sus datos.</p>' if urg.get('cargados_a_mano') else '')
            + '<p>Antes de usar un dato, confírmelo en la <a href="https://tramitacion.senado.cl/appsenado/templates/tramitacion/index.php" rel="noopener">'
            'página de tramitación del Senado</a>. Este aviso se retirará cuando se restablezca la lectura.</p></div></div>')


def organo_corto(x):
    """«Comisión de Hacienda» → «Hacienda»; Sala → «Sala»; investigadoras → «Investigadora CEI 12» (igual que assets/app.js)."""
    if x.get('tipo') == 'sala':
        return 'Sala'
    o = str(x.get('organo') or '')
    m = re.search(r'\(CEI\s*(\d+)\)', o)
    if m:
        return f'Investigadora CEI {m.group(1)}'
    o = re.split(r'\s+-{1,2}\s+|\s+–\s+', re.sub(r'(?i)^Comisi[oó]n\s+(de\s+la\s+|del\s+|de\s+)?', '', o))[0]
    return recortar(o[:1].upper() + o[1:], 70)


def filas_de_sesion(x):
    """(boletín, refundidos, texto) de cada cosa que trata una sesión, en orden (igual que assets/app.js)."""
    if x.get('tipo') == 'sala' and x.get('puntos'):
        return [((p.get('boletines') or [''])[0], (p.get('boletines') or [])[1:], recortar(p.get('texto', ''), 200)) for p in x['puntos']]
    if x.get('boletines'):
        return [(b, [], '') for b in x['boletines']]
    if x.get('tipo') == 'sala':
        return [('', [], f"Sesión {str(x.get('numero')) + '.ª' if x.get('numero') else ''}{', ' + x['clase'].lower() if x.get('clase') else ''} · Tabla por confirmar")]
    return [('', [], recortar(' '.join(x.get('materias') or []), 200) or 'Sin materia informada')]


def tabla_estatica(urg, ag, idx):
    """La tabla de actividad de la portada para los próximos 7 días, en HTML simple (assets/app.js la reemplaza)."""
    hoy = hoy_chile()
    lim = (hoy + dt.timedelta(days=6)).isoformat()
    por_b = {x['boletin']: x for x in urg.get('proyectos', [])}
    ses = sorted([x for x in (ag.get('sesiones') or []) if hoy.isoformat() <= x.get('fecha', '') <= lim],
                 key=lambda x: (x['fecha'], x.get('hora') or '99:99', x.get('camara', ''), x.get('organo', '')))
    filas, citados = [], set()
    for x in ses:
        cuando = f'{fecha_larga(x["fecha"], dia=True)}{" · " + esc(x.get("hora")) if x.get("hora") else ""}'
        donde = f'{esc(organo_corto(x))}, {"Senado" if x.get("camara") == "Senado" else "Cámara"}'
        act = 'Sin efecto' if x.get('estado') == 'sin efecto' else esc(x.get('actividad', ''))
        for b, otros, texto in filas_de_sesion(x):
            if b:
                citados.add(b)
                nombre = esc(recortar(nombre_proyecto(b, urg, ag, idx), 200))
                que = (f'<a href="{{{{BASE}}}}p/{esc(b)}.html">{nombre}</a>' if tiene_pagina(b, urg, ag, idx) else nombre) + f' (boletín {esc(b)}{", refundido con " + esc(", ".join(otros)) if otros else ""})'
                if not tiene_pagina(b, urg, ag, idx):
                    que += f'. Sin datos oficiales para este número. {aviso_html(b, urg, ag, idx)}'
                v = (por_b.get(b) or {}).get('urgencia_vigente') or {}
                e = (ag.get('especiales') or {}).get(b) or {}
                if v.get('estado') == 'vigente' and (v.get('vence') or '') >= hoy.isoformat():
                    urgencia = f'{esc(v.get("tipo"))}, vence el {fecha_larga(v.get("vence"))}'
                elif (e.get('plazo') or '') >= hoy.isoformat():
                    urgencia = f'Plazo constitucional, vence el {fecha_larga(e["plazo"])}'
                else:
                    urgencia = ''
            else:
                que, urgencia = esc(texto), ''
            filas.append(f'<tr><td>{cuando}</td><td>{donde}</td><td>{que}</td><td>{act}</td><td>{urgencia}</td><td></td></tr>')
    sin = sorted([x for x in urg.get('proyectos', []) if (x.get('urgencia_vigente') or {}).get('estado') == 'vigente'
                  and (x['urgencia_vigente'].get('vence') or '') >= hoy.isoformat() and x['boletin'] not in citados],
                 key=lambda x: x['urgencia_vigente']['vence'])
    if sin:
        filas.append('<tr><td colspan="6"><b>Con urgencia, sin sesión citada</b></td></tr>')
        for x in sin:
            v = x['urgencia_vigente']
            filas.append(f'<tr><td>Sin sesión citada</td><td>{"Senado" if x.get("camara_actual") == "Senado" else "Cámara"}</td>'
                         f'<td><a href="{{{{BASE}}}}p/{esc(x["boletin"])}.html">{esc(recortar(nombre_proyecto(x["boletin"], urg, ag, idx), 200))}</a> (boletín {esc(x["boletin"])})</td>'
                         f'<td></td><td>{esc(v.get("tipo"))}, vence el {fecha_larga(v["vence"])}</td><td></td></tr>')
    return ''.join(filas) or '<tr><td colspan="6" class="vacio">Cargando…</td></tr>'


def agenda_estatica(urg, ag, idx):
    hoy = hoy_chile()
    lim = (hoy + dt.timedelta(days=13)).isoformat()
    ses = [x for x in (ag.get('sesiones') or []) if x.get('estado') != 'sin efecto' and x.get('boletines')
           and hoy.isoformat() <= x['fecha'] <= lim]
    if not ses:
        return '<p class="vacio">Cargando…</p>'
    por_dia = {}
    for x in sorted(ses, key=lambda x: (x['fecha'], x.get('hora', ''))):
        por_dia.setdefault(x['fecha'], []).append(x)
    partes = []
    for f, lista in por_dia.items():
        li = ''.join(
            f'<li><b>{esc(x.get("hora"))}</b> {esc(x.get("camara"))}, {esc(x.get("organo"))}: '
            + '; '.join((f'<a href="{{{{BASE}}}}p/{esc(b)}.html">{esc(recortar(nombre_proyecto(b, urg, ag, idx), 160))}</a> (boletín {esc(b)})'
                         if tiene_pagina(b, urg, ag, idx) else f'boletín {esc(b)}, sin datos oficiales para ese número. {aviso_html(b, urg, ag, idx)}') for b in x['boletines'])
            + '</li>' for x in lista)
        partes.append(f'<section><h2>{esc(fecha_larga(f, dia=True))}</h2><ul>{li}</ul></section>')
    return '<h2 class="solo-lector">Citaciones confirmadas de las próximas dos semanas</h2>' + ''.join(partes)


RE_META = re.compile(r'<!--meta\s+(\{.*?\})\s*-->', re.S)


def construir_sitio(v):
    analisis = entregas_todas()
    urg = leer_json(ruta('data', 'urgencias.json'), {'proyectos': []})
    ag = leer_json(ruta('data', 'agenda.json'), {'proyectos': {}})
    idx = indice_fichas()
    locales = {a.get('ruta'): a for a in leer_json(ruta('data', 'analisis.json'), {'entregas': []})['entregas']}
    reemplazos = {'{{DESTACADO}}': destacado(analisis), '{{LISTA_ANALISIS}}': lista_analisis(analisis),
                  '{{GLOSARIO}}': glosario_html(), '{{TABLA_ESTATICA}}': tabla_estatica(urg, ag, idx),
                  '{{AGENDA_ESTATICA}}': agenda_estatica(urg, ag, idx), '{{AVISO_SENADO}}': aviso_senado(urg)}
    for fuente in sorted(glob.glob(ruta('fuente', '**', '*.html'), recursive=True)):
        rel = os.path.relpath(fuente, ruta('fuente')).replace(os.sep, '/')
        with open(fuente, encoding='utf-8') as f:
            texto = f.read()
        m = RE_META.search(texto)
        meta = json.loads(m.group(1)) if m else {}
        cuerpo = RE_META.sub('', texto).strip()
        for k, val in reemplazos.items():
            cuerpo = cuerpo.replace(k, val)
        base = '/' if rel == '404.html' else '../' * rel.count('/')
        cuerpo = cuerpo.replace('{{BASE}}', base).replace('{{APORTE}}', APORTE)
        url = '' if rel == 'index.html' else rel
        extra = ''
        if rel == 'index.html':
            extra = ld_sitio(meta.get('descripcion', ''))
        elif rel == 'glosario.html':
            extra = ld_glosario(meta.get('descripcion', ''))
        elif meta.get('og_tipo') == 'article' and rel in locales:
            a = locales[rel]
            extra = (f'<meta property="article:published_time" content="{esc(a.get("fecha"))}">\n'
                     + ld_articulo(meta.get('og_titulo') or meta.get('titulo'), meta.get('descripcion', ''), f'{SITIO}/{rel}', a.get('fecha'), autor=a.get('autor')))
        escribir(ruta(rel), layout(cuerpo, base=base, titulo=meta.get('titulo', 'Urgencias Kast'), descripcion=meta.get('descripcion', ''),
                                   pagina=meta.get('pagina', 'texto'), nav=meta.get('nav', ''), ruta_url=url,
                                   og_tipo=meta.get('og_tipo', 'website'), og_titulo=meta.get('og_titulo'), v=v, extra_head=extra))
        print('Página', rel)


def entregas_todas():
    """Entregas de la serie: las alojadas aquí (data/analisis.json) y las que publica locomun.cl
    (data/locomun.json, copia del feed de Lo Común que la acción renueva cada tres horas)."""
    locales = leer_json(ruta('data', 'analisis.json'), {'entregas': []})['entregas']
    externas = (leer_json(ruta('data', 'locomun.json'), {}) or {}).get('publicaciones') or []
    todas = [dict(a) for a in locales]
    for e in externas:
        if not e.get('titulo') or not str(e.get('url', '')).startswith('https://'):
            continue
        if any(a.get('serie') == e.get('serie') and a.get('numero') == e.get('numero') for a in todas):
            continue
        todas.append({'serie': e.get('serie', 'Prueba pública'), 'numero': e.get('numero', ''), 'titulo': e['titulo'],
                      'autor': e.get('autor', ''), 'fecha': e.get('fecha', ''), 'fecha_texto': e.get('fecha_texto', ''),
                      'minutos': e.get('minutos'), 'resumen': e.get('resumen', ''), 'url': e['url']})
    todas.sort(key=lambda a: (a.get('fecha') or '', str(a.get('numero'))), reverse=True)
    return todas


def enlace_entrega(a):
    return ('{{BASE}}' + esc(a['ruta'])) if a.get('ruta') else esc(a['url'])


def tarjeta_entrega(a, nivel=3):
    externo = not a.get('ruta')
    rel = ' rel="noopener"' if externo else ''
    meta = ' · '.join(x for x in [a.get('autor'), a.get('fecha_texto'), f'Lectura de {a["minutos"]} minutos' if a.get('minutos') else '',
                                  'en locomun.cl' if externo else ''] if x)
    rotulo = ' · '.join(x for x in [esc(a.get('serie') or ''), f'N.° {esc(a["numero"])}' if a.get('numero') else ''] if x) or 'Análisis'
    return (f'<article class="tarjeta destacado-analisis"><div class="lado"><p class="num-bloque">{rotulo}</p>'
            f'<h{nivel}><a href="{enlace_entrega(a)}"{rel}>{esc(a["titulo"])}</a></h{nivel}>'
            f'<p class="nota">{esc(meta)}</p></div>'
            f'<div class="lado"><p>{esc(a["resumen"])}</p><a class="boton" href="{enlace_entrega(a)}"{rel}>Leer el análisis</a></div></article>')


def destacado(entregas):
    if not entregas:
        return ''
    anteriores = ''
    if len(entregas) > 1:
        enlaces = []
        for a in entregas[1:4]:
            rel = '' if a.get('ruta') else ' rel="noopener"'
            enlaces.append(f'<a href="{enlace_entrega(a)}"{rel}>N.° {esc(a["numero"])}, {esc(recortar(a["titulo"], 70))}</a>')
        anteriores = ('<p class="nota">Entregas anteriores: ' + ' · '.join(enlaces)
                      + ' · <a href="{{BASE}}analisis.html">Ver la serie</a></p>')
    return tarjeta_entrega(entregas[0]) + anteriores


def lista_analisis(entregas):
    return ''.join(tarjeta_entrega(a, 2) for a in entregas)


def glosario_datos():
    return leer_json(ruta('data', 'glosario.json'), {'grupos': []})


def glosario_html():
    partes = []
    for g in glosario_datos()['grupos']:
        filas = ''.join(f'<div class="termino-def" id="{esc(k)}"><dt>{esc(v[0])}</dt><dd>{esc(v[1])}</dd></div>' for k, v in g['terminos'].items())
        partes.append(f'<article class="tarjeta"><div class="tarjeta-cuerpo prosa glosario"><h2>{esc(g["titulo"])}</h2><dl>{filas}</dl></div></article>')
    return ''.join(partes)


def ld_glosario(descripcion):
    """Glosario como DefinedTermSet: cada término con su definición y la dirección de su ancla en glosario.html."""
    url = f'{SITIO}/glosario.html'
    terminos = [{'@type': 'DefinedTerm', '@id': f'{url}#{k}', 'url': f'{url}#{k}', 'termCode': k, 'name': v[0],
                 'description': v[1], 'inDefinedTermSet': {'@id': url}}
                for g in glosario_datos()['grupos'] for k, v in g['terminos'].items()]
    return jsonld({'@context': 'https://schema.org', '@graph': [
        {'@type': 'DefinedTermSet', '@id': url, 'url': url, 'name': 'Glosario de Urgencias Kast', 'description': descripcion,
         'inLanguage': 'es-CL', 'publisher': {'@id': ORG_LC['@id']}, 'hasDefinedTerm': [{'@id': t['@id']} for t in terminos]},
    ] + terminos})


def construir_glosario_js():
    plano = {}
    for g in glosario_datos()['grupos']:
        plano.update(g['terminos'])
    escribir(ruta('assets', 'glosario.js'), '/* Generado desde data/glosario.json por scripts/paginas.py. */\nwindow.UK_GLOSARIO = '
             + json.dumps(plano, ensure_ascii=False, indent=1) + ';\n')


def recortar(s, n):
    s = re.sub(r'\s+', ' ', str(s or '')).strip()
    return s if len(s) <= n else s[:n - 1].rsplit(' ', 1)[0] + '…'


def indice_fichas():
    idx = {}
    for r in sorted(glob.glob(ruta('data', 'fichas', '*.json'))):
        if os.path.basename(r) == 'indice.json':
            continue
        f = leer_json(r)
        if f and f.get('version') == 2 and f.get('boletin'):
            idx[f['boletin']] = {'sintesis': f.get('sintesis', ''), 'nivel': f.get('nivel', ''), 'publicado': f.get('publicado', ''),
                                 'materia': f.get('materia', ''), 'revision': f.get('estado_revision', 'aprobada'),
                                 'busqueda_prensa': f.get('busqueda_prensa') or []}
    escribir(ruta('data', 'fichas', 'indice.json'), json.dumps(idx, ensure_ascii=False, indent=1) + '\n')
    return idx


def construir_fichas(v):
    urg = leer_json(ruta('data', 'urgencias.json'), {'proyectos': []})
    ag = leer_json(ruta('data', 'agenda.json'), {'proyectos': {}})
    idx = indice_fichas()
    proyectos = {p['boletin']: p for p in urg.get('proyectos', [])}
    for b, p in (ag.get('proyectos') or {}).items():
        proyectos.setdefault(b, p)
    boletines = set(proyectos) | set(idx)
    # Conserva las páginas ya publicadas aunque el proyecto salga del seguimiento: un enlace compartido no debe romperse.
    boletines |= {os.path.basename(r)[:-5] for r in glob.glob(ruta('p', '*.html'))}
    for b in sorted(boletines):
        p = proyectos.get(b) or {}
        f = idx.get(b) or {}
        titulo = f.get('sintesis') or p.get('titulo') or f'Boletín {b}'
        if f.get('sintesis'):
            desc = descripcion_ficha(f['sintesis'])
        else:
            urgv = (p.get('urgencia_vigente') or {}).get('tipo')
            desc = f'Boletín {b}' + (f', con urgencia {urgv.lower()}' if urgv else '') + '. Plazos, tramitación y fuentes oficiales, explicados.'
        F = leer_json(ruta('data', 'fichas', f'{b}.json')) if f else None
        pub = f.get('publicado') or ''
        # El contenido lo dibuja assets/app.js; scripts/prerender.mjs lo escribe además entre los marcadores, idéntico.
        cuerpo = (aviso_senado(urg, leido_a_mano(b, urg, ag)) + '<div id="ficha"><!--pre--><div class="envoltura"><p class="vacio">Cargando la ficha…</p></div><!--/pre--></div>'
                  + relacionados(b, urg, ag, idx, F, pub))
        # Sin ficha, la página es solo una reseña de datos oficiales (o un aviso de que el proyecto salió del seguimiento):
        # no se pide indexarla. Apenas el proyecto tiene ficha, la marca desaparece sola en la siguiente generación.
        sin_indexar = '' if f else '<meta name="robots" content="noindex,follow">\n'
        extra = (sin_indexar + (f'<meta property="article:published_time" content="{esc(pub)}">\n' if pub else '')
                 + ld_articulo(recortar(titulo, 110), desc, f'{SITIO}/p/{b}.html', pub or None, (F or {}).get('consultado'), migas=[('Urgencias Kast', f'{SITIO}/'), (f'Boletín {b}', f'{SITIO}/p/{b}.html')]))
        escribir(ruta('p', f'{b}.html'), layout(cuerpo, base='../', titulo=titulo_ficha(b, f, p), descripcion=desc,
                                               pagina='ficha', ruta_url=f'p/{b}.html', og_tipo='article', og_titulo=recortar(titulo, 120),
                                               attr_body=f' data-boletin="{esc(b)}"', v=v, extra_head=extra))
    print(f'Páginas por proyecto: {len(boletines)}')
    return urg, ag, idx, sorted(boletines)


def construir_feed(urg, ag, idx):
    hoy = hoy_chile()
    lim = (hoy + dt.timedelta(days=6)).isoformat()
    ps = urg.get('proyectos', [])

    def titulo(b):
        p = next((x for x in ps if x['boletin'] == b), None) or (ag.get('proyectos') or {}).get(b) or {}
        return p.get('titulo', '')

    vig = [p for p in ps if (p.get('urgencia_vigente') or {}).get('estado') == 'vigente' and (p['urgencia_vigente'].get('vence') or '') >= hoy.isoformat()]
    vig.sort(key=lambda p: p['urgencia_vigente']['vence'])
    sesiones = [s for s in (ag.get('sesiones') or []) if s.get('estado') != 'sin efecto' and s.get('boletines') and s['fecha'] <= lim]
    analisis = leer_json(ruta('data', 'analisis.json'), {'entregas': []})['entregas']  # solo las alojadas aquí
    feed = {
        'sitio': SITIO,
        'descripcion': 'Resumen de Urgencias Kast para otros sitios de Lo Común. Se actualiza cada tres horas.',
        'actualizado': urg.get('actualizado'),
        'conteos': {
            'urgencias_vigentes': len(vig),
            'discusion_inmediata': sum(1 for p in vig if p['urgencia_vigente'].get('tipo') == 'Discusión inmediata'),
            'vencen_7_dias': sum(1 for p in vig if p['urgencia_vigente']['vence'] <= lim),
            'citaciones_7_dias': len(sesiones),
        },
        'proximos_vencimientos': [{
            'boletin': p['boletin'], 'titulo': p['titulo'], 'sintesis': (idx.get(p['boletin']) or {}).get('sintesis', ''),
            'urgencia': p['urgencia_vigente'].get('tipo'), 'vence': p['urgencia_vigente']['vence'], 'url': f'{SITIO}/p/{p["boletin"]}.html'}
            for p in vig[:6]],
        'agenda': [{
            'fecha': s['fecha'], 'hora': s.get('hora', ''), 'camara': s.get('camara', ''), 'organo': s.get('organo', ''),
            'proyectos': [{'boletin': b, 'titulo': titulo(b), 'sintesis': (idx.get(b) or {}).get('sintesis', ''), 'url': f'{SITIO}/p/{b}.html'} for b in s['boletines'] if tiene_pagina(b, urg, ag, idx)]}
            for s in sesiones[:12]],
        'fichas_recientes': sorted([{'boletin': b, 'sintesis': f['sintesis'], 'publicado': f.get('publicado', ''), 'url': f'{SITIO}/p/{b}.html'}
                                    for b, f in idx.items()], key=lambda x: x['publicado'], reverse=True)[:6],
        'analisis': [{k: a[k] for k in ('serie', 'numero', 'titulo', 'autor', 'fecha', 'resumen')} | {'url': f'{SITIO}/{a["ruta"]}'} for a in analisis],
    }
    feed['agenda'] = [x for x in feed['agenda'] if x['proyectos']]  # sin sesiones cuyos boletines no tienen página
    escribir(ruta('data', 'feed.json'), json.dumps(feed, ensure_ascii=False, indent=1) + '\n')


def huella_proyecto(b, urg, ag):
    """Resumen de lo que, si cambia, cambia lo que ve el lector: texto de la ficha, etapa, urgencia, trámites y resultados."""
    import hashlib
    f = leer_json(ruta('data', 'fichas', f'{b}.json')) or {}
    f = {k: v for k, v in f.items() if k not in ('consultado', 'busqueda_prensa')}
    pr = next((x for x in urg.get('proyectos', []) if x['boletin'] == b), None) or (ag.get('proyectos') or {}).get(b) or {}
    vig = pr.get('urgencia_vigente') or {}
    datos = {'ficha': f,
             'estado': [pr.get(k) for k in ('etapa', 'subetapa', 'estado', 'urgencia_actual')],
             'urgencia': [vig.get(k) for k in ('tipo', 'desde', 'vence', 'estado')],
             'urgencias': len(pr.get('urgencias') or []), 'tramites': len(pr.get('tramites') or [])}
    return hashlib.sha1(json.dumps(datos, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]


def fechas_cambio(boletines, urg, ag):
    """Fecha real del último cambio de cada ficha, guardada en data/lastmod.json.
    La fecha cambia solo cuando cambia la huella del proyecto; si no cambia, se conserva la anterior."""
    arch = ruta('data', 'lastmod.json')
    previo = leer_json(arch, {}) or {}
    hoy = hoy_chile()
    salida = {}
    for b in boletines:
        h = huella_proyecto(b, urg, ag)
        ant = previo.get(b)
        if ant and ant.get('h') == h:
            salida[b] = ant
            continue
        f = leer_json(ruta('data', 'fichas', f'{b}.json')) or {}
        if ant:
            fecha = str(hoy)
        else:
            # Primera vez que se ve el proyecto: se parte de la fecha conocida más cercana al último cambio.
            fecha = str(f.get('consultado') or f.get('publicado') or '')[:10]
        salida[b] = {'h': h, 'f': fecha}
    escribir(arch, json.dumps(salida, ensure_ascii=False, indent=0, sort_keys=True) + '\n')
    return {b: v['f'] for b, v in salida.items()}


def construir_mapa(boletines, idx=None, fechas=None):
    idx = idx or {}
    fechas = fechas or {}
    fijas = ['', 'agenda.html', 'como-leer.html', 'glosario.html', 'asesoria.html', 'aportar.html', 'privacidad.html', 'analisis.html', 'analisis/falsabilidad-kast.html']
    urls = [(f'{SITIO}/{u}', '') for u in fijas] + [(f'{SITIO}/p/{b}.html', fechas.get(b, '')) for b in boletines if b in idx]
    escribir(ruta('sitemap.xml'), '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
             + ''.join(f'  <url><loc>{u}</loc>' + (f'<lastmod>{m}</lastmod>' if m else '') + '</url>\n' for u, m in urls) + '</urlset>\n')


def construir_llms():
    feed = leer_json(ruta('data', 'feed.json'), {})
    recientes = ''.join(f'- [{recortar(x["sintesis"], 160)}]({x["url"]}) (boletín {x["boletin"]})\n' for x in feed.get('fichas_recientes', []))
    series = ''.join(f'- [{a["serie"]} N.° {a["numero"]}: {a["titulo"]}]({SITIO}/{a["ruta"]}): {recortar(a["resumen"], 200)}\n'
                     for a in (leer_json(ruta('data', 'analisis.json'), {'entregas': []})['entregas']))
    escribir(ruta('llms.txt'), f'''# Urgencias Kast

> Seguimiento gratuito de las urgencias que el Ejecutivo pone a los proyectos de ley y de la agenda legislativa de dos semanas del Congreso Nacional de Chile. Cada proyecto tiene una ficha con resumen con fuente por oración, posiciones de organizaciones, urgencia y tramitación explicadas. Es una producción pública de Lo Común: Laboratorio de Relato y Producción Narrativa ({LOCOMUN}/), bajo licencia CC BY-SA 4.0.

Los datos oficiales se actualizan cada tres horas desde el Senado y la Cámara de Diputadas y Diputados. Las fichas con el aviso "Revisión pendiente · piloto de prueba" las redactó un sistema automático y el equipo aún no las revisa; cada oración enlaza a su fuente, y ante una duda vale lo que dice la fuente.

## Páginas

- [Inicio y tabla de proyectos]({SITIO}/): proyectos en la agenda del Congreso o con urgencia vigente.
- [Agenda de dos semanas]({SITIO}/agenda.html): citaciones de comisiones y proyectos con urgencia por vencer.
- [Cómo leer Urgencias Kast]({SITIO}/como-leer.html): qué es una urgencia, cómo se calculan los plazos y el método de cada ficha.
- [Glosario]({SITIO}/glosario.html): términos de la tramitación legislativa y del método, en lenguaje sencillo.
- [Prueba pública]({SITIO}/analisis.html): serie de análisis de fondo de Lo Común.
- [Asesoría]({SITIO}/asesoria.html): asesoría de Lo Común para parlamentarios, bancadas y partidos.
- [Privacidad y datos personales]({SITIO}/privacidad.html): qué datos personales se guardan, dónde, con qué servicios y cómo pedir su borrado.

## Datos en formato JSON

- [Urgencias]({SITIO}/data/urgencias.json): proyectos con urgencia, etapas, trámites y renovaciones.
- [Agenda]({SITIO}/data/agenda.json): citaciones de las próximas dos semanas.
- [Resumen del sitio]({SITIO}/data/feed.json): cifras del día, próximos plazos y fichas recientes.
- [Índice de fichas]({SITIO}/data/fichas/indice.json): síntesis y estado de revisión de cada ficha.
- [Mapa del sitio]({SITIO}/sitemap.xml): todas las páginas, con una ficha por proyecto en /p/BOLETIN.html.
- [Texto completo]({SITIO}/llms-full.txt): método, glosario y el texto de cada ficha, tal como se publica.

## Fichas recientes

{recientes}
## Prueba pública

{series}
## Contacto

- Correos, correcciones y asesorías: {CORREO}
''')


def principal():
    construir_glosario_js()
    v = version()
    if '--sitio' in sys.argv:
        construir_sitio(v)
    urg, ag, idx, boletines = construir_fichas(v)
    construir_feed(urg, ag, idx)
    construir_erratas(urg, ag, idx)
    construir_mapa(boletines, idx, fechas_cambio(boletines, urg, ag))
    construir_llms()


if __name__ == '__main__':
    principal()
