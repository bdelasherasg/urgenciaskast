"""Pruebas de la lectura de camara.cl, con páginas reales de la semana 2026-49 guardadas en pruebas/fixtures."""
import contextlib
import datetime as dt
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, '..', 'scripts'))
import camara_scraper as C  # noqa: E402


def fixture(nombre):
    with open(os.path.join(AQUI, 'fixtures', nombre), encoding='utf-8') as f:
        return f.read()


CITACIONES = fixture('camara_citaciones_2026-49.html')
RESULTADOS = fixture('camara_resultados_2026-49.html')
VACIA = '<h4>Citaciones </h4>'


class Lectura(unittest.TestCase):
    def test_citaciones(self):
        r = C.parse_citaciones(CITACIONES)
        self.assertEqual(len(r), 32)
        self.assertEqual((r[0]['fecha'], r[0]['horario'], r[0]['estado']), ('2026-11-30', '15:30 a 16:50', 'sin efecto'))
        self.assertEqual(r[0]['lugar'], 'Sala Pedro Pablo Álvarez-Salamanca, tercer nivel (Presencial)')
        self.assertTrue(any(x['organo'].startswith('Comisión Especial Investigadora (CEI 12) ') for x in r))
        self.assertTrue(all(len(m) <= 500 for x in r for m in x['materias']))

    def test_resultados(self):
        sesiones, r = C.parse_resultados(RESULTADOS)
        self.assertEqual((len(sesiones), len(r)), (29, 37))
        self.assertTrue(all(x['boletines'] and x['fecha'] and x['hora'] for x in r))
        self.assertFalse(any('Asistentes:' in x['resultado'] for x in r))

    def test_hitos(self):
        self.assertEqual(C.hito_de(''), 'Sin resultado informado')
        self.assertEqual(C.hito_de('Pendiente'), 'Quedó pendiente')
        self.assertEqual(C.hito_de('Se aprobó en general.'), 'Aprobado en general')

    def test_una_semana_sin_sesiones_no_es_un_error(self):
        self.assertEqual(C.parse_citaciones(VACIA), [])

    def test_paginas_raras(self):
        for html in ('', '<title>Just a moment...</title>', CITACIONES.replace('<td>15:30 a 16:50</td>', '<td></td>'),
                     CITACIONES.replace('class="w40"', 'class="otra"'), CITACIONES.replace('LUNES, 30 DE NOVIEMBRE DE 2026', '')):
            with self.assertRaises(C.LecturaRara):
                C.parse_citaciones(html)


class Guardado(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(self.carpeta.cleanup)
        self.cit, self.res = (os.path.join(self.carpeta.name, n) for n in ('c.json', 'r.json'))
        for ruta, clave in ((self.cit, 'sesiones'), (self.res, 'resultados')):
            with open(ruta, 'w', encoding='utf-8') as f:
                json.dump({clave: [{'fecha': '2026-11-25', 'hora': '10:00', 'horario': '10:00', 'organo': 'Anterior'}]}, f)

    def correr(self, citaciones, resultados):
        paginas = {'citaciones': iter(citaciones), 'resultados': iter(resultados)}
        with mock.patch.multiple(C, CITACIONES=self.cit, RESULTADOS=self.res), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return C.principal(lambda url: next(paginas['citaciones' if 'citaciones' in url else 'resultados']), dt.date(2026, 12, 2), 0)

    def leer(self, ruta, clave):
        with open(ruta, encoding='utf-8') as f:
            return json.load(f)[clave]

    def test_agrega_sin_duplicar(self):
        for _ in range(2):
            self.assertEqual(self.correr([CITACIONES, VACIA], ['<h4>Resultados </h4>', RESULTADOS]), 0)
        self.assertEqual(len(self.leer(self.cit, 'sesiones')), 33)
        self.assertEqual(len(self.leer(self.res, 'resultados')), 38)

    def test_lectura_vacia_o_rara_conserva_lo_anterior(self):
        for citaciones in ([VACIA, VACIA], [CITACIONES, '<h1>Error</h1>']):
            self.assertEqual(self.correr(citaciones, ['<h4>Resultados </h4>', '']), 1)
            self.assertEqual(len(self.leer(self.cit, 'sesiones')), 1)
            self.assertEqual(len(self.leer(self.res, 'resultados')), 1)

    def test_una_pagina_rechazada_se_reintenta_una_sola_vez(self):
        for rechazos, salida in ((1, 0), (2, 1)):
            pedidas = []

            def abrir(url):
                pedidas.append(url)
                if pedidas.count(url) <= rechazos and '2026-49' in url:
                    raise C.LecturaRara('la página respondió 403')
                return (CITACIONES if 'citaciones' in url else RESULTADOS) if '2026-49' in url else VACIA if 'citaciones' in url else '<h4>Resultados </h4>'
            with mock.patch.multiple(C, CITACIONES=self.cit, RESULTADOS=self.res), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(C.principal(abrir, dt.date(2026, 12, 2), 0), salida)
            self.assertEqual(max(pedidas.count(u) for u in pedidas), 2)


if __name__ == '__main__':
    unittest.main()
