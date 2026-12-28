"""Copias de data/lecturas/ (las deja scripts/lector_chrome.mjs): cuándo se usan, qué hora muestran y qué no pueden borrar."""
import contextlib
import datetime as dt
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'scripts'))
import actualizar as A  # noqa: E402
import agenda as G  # noqa: E402
import camara_scraper as C  # noqa: E402
import senado_comisiones as SC  # noqa: E402
from test_a_mano import xml  # noqa: E402

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fixtures')
AHORA = dt.datetime(2026, 12, 28, 10, 0, tzinfo=A.ZONA_CHILE)
RECIENTE, VIEJA = '2026-12-28T07:31-03:00', '2026-12-20T07:31-03:00'
URGENCIA = {'tipo': 'Suma', 'ingreso': '2026-12-20', 'retiro': None, 'camara': 'Cámara de Diputados', 'oficio': '1'}


def fixture(nombre):
    with open(os.path.join(FIXTURES, nombre), 'rb') as f:
        return f.read()


def rechazo(*a, **k):
    raise OSError('HTTP Error 403: Forbidden')


class ConCopias(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir, self.indice = d.name, {}
        cambios = mock.patch.multiple(A, LECTURAS=self.dir, SALIDA=os.path.join(self.dir, 'urgencias.json'), A_MANO=os.path.join(self.dir, 'a_mano'),
                                      EXTRA=os.path.join(self.dir, 'no-existe'), ahora_chile=lambda: AHORA, errores=[], fallidos=set(), leidas={})
        cambios.start()
        self.addCleanup(cambios.stop)
        for p in (mock.patch.object(A.urllib.request, 'urlopen', rechazo), mock.patch.object(A.time, 'sleep'),
                  contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO())):
            p.__enter__()
            self.addCleanup(p.__exit__, None, None, None)
        os.mkdir(A.A_MANO)

    def copiar(self, url, contenido, leido=RECIENTE):
        archivo = f'{len(self.indice)}.txt'
        with open(os.path.join(self.dir, archivo), 'wb') as f:
            f.write(contenido)
        self.indice[url] = {'archivo': archivo, 'leido': leido}
        with open(os.path.join(self.dir, 'indice.json'), 'w', encoding='utf-8') as f:
            json.dump(self.indice, f)

    def ficha(self, boletin, urgencia='Suma', leido=RECIENTE):
        self.copiar(A.URL_SENADO_BOLETIN.format(num=boletin.split('-')[0]), xml(boletin, urgencia, '20/12/2026').encode(), leido)

    def a_mano(self, boletin, leido, urgencia='Suma'):
        with open(os.path.join(A.A_MANO, boletin + '.json'), 'w', encoding='utf-8') as f:
            json.dump({'leido': leido, 'xml': xml(boletin, urgencia, '20/12/2026')}, f)

    def correr(self, *publicados, senado_al='2026-11-30T05:35-03:00'):
        previos = [{'boletin': b, 'urgencia_actual': 'Suma', 'estado': 'En tramitación', 'urgencias': [URGENCIA], 'tramites': [],
                    'sin_confirmar_desde': '2026-11-30'} for b in publicados]
        with open(A.SALIDA, 'w', encoding='utf-8') as f:
            json.dump({'senado_al': senado_al, 'proyectos': previos}, f)
        A.principal()
        with open(A.SALIDA, encoding='utf-8') as f:
            d = json.load(f)
        return d, {p['boletin']: p for p in d['proyectos']}


class Bajar(ConCopias):
    def test_copia_reciente(self):
        self.copiar('https://x/1', b'hola')
        self.assertEqual((A.bajar('https://x/1'), A.hora_lectura('https://x/1'), A.errores), (b'hola', RECIENTE, []))

    def test_copia_vieja_ausente_o_indice_roto(self):
        self.copiar('https://x/1', b'hola', VIEJA)
        self.assertIsNone(A.bajar('https://x/1'))
        self.assertIsNone(A.bajar('https://x/2'))
        with open(os.path.join(self.dir, 'indice.json'), 'w') as f:
            f.write('{')
        self.assertIsNone(A.bajar('https://x/1'))
        self.assertEqual(len(A.errores), 3)

    def test_si_la_fuente_responde_no_se_usa_la_copia(self):
        self.copiar('https://x/1', b'copia')
        A.bajar('https://x/1')
        with mock.patch.object(A.urllib.request, 'urlopen', lambda *a, **k: io.BytesIO(b'directa')):
            self.assertEqual(A.bajar('https://x/1'), b'directa')
        self.assertEqual(A.hora_lectura('https://x/1'), AHORA.isoformat(timespec='minutes'))


class Urgencias(ConCopias):
    def test_confirma_quita_y_descubre(self):
        self.ficha('18001-07', leido='2026-12-28T07:40-03:00')
        self.ficha('18002-07', urgencia='')
        self.ficha('18003-07')
        self.copiar(A.URL_PORTAL_URGENCIAS, json.dumps({'data': [{'BOLETIN': '18003-07', 'URGENCIA': 'Suma', 'FECHA_INGRESO': '2026-12-21'},
                                                                 {'BOLETIN': '18004-07', 'URGENCIA': 'Simple'}]}).encode())
        self.assertEqual(A.candidatos(), ['18003-07'])
        d, ps = self.correr('18001-07', '18002-07')
        self.assertEqual(set(ps), {'18001-07', '18003-07'})
        self.assertNotIn('sin_confirmar_desde', ps['18001-07'])
        self.assertEqual(d['senado_al'], RECIENTE)      # la lectura más antigua, no la hora de esta ejecución
        self.assertEqual(d['conservados_sin_respuesta'], 0)

    def test_un_boletin_citado_con_otra_terminacion_no_duplica_el_proyecto(self):
        self.ficha('18003-07')
        with mock.patch.object(A, 'candidatos', lambda: ['18003-07', '18003-26']):
            self.assertEqual([p['boletin'] for p in self.correr()[0]['proyectos']], ['18003-07'])

    def test_proyecto_sin_respuesta_se_conserva_y_el_aviso_sigue(self):
        self.ficha('18001-07')
        self.ficha('18002-07', urgencia='', leido=VIEJA)   # una copia vieja no confirma nada
        d, ps = self.correr('18001-07', '18002-07')
        self.assertEqual(ps['18002-07']['sin_confirmar_desde'], '2026-11-30')
        self.assertEqual((d['senado_al'], d['conservados_sin_respuesta']), ('2026-11-30T05:35-03:00', 1))

    def test_una_copia_anterior_a_lo_publicado_no_lo_reemplaza(self):
        self.ficha('18001-07', urgencia='')
        d, ps = self.correr('18001-07', senado_al='2026-12-28T09:00-03:00')
        self.assertIn('18001-07', ps)
        self.assertEqual(d['senado_al'], '2026-12-28T09:00-03:00')

    def test_entre_copia_y_carga_manual_gana_la_mas_reciente(self):
        for b in ('18001-07', '18002-07'):
            self.ficha(b)
        self.a_mano('18001-07', '2026-12-28T09:00', urgencia='')
        self.a_mano('18002-07', '2026-12-27T09:00', urgencia='')
        self.assertEqual(set(self.correr('18001-07', '18002-07')[1]), {'18002-07'})


class Agenda(ConCopias):
    def correr_agenda(self, manual=None):
        rutas = {k: os.path.join(self.dir, k + '.json') for k in ('SALIDA', 'CITACIONES_ASISTIDAS', 'CITACIONES_SENADO', 'TABLA_SALA', 'VOTACIONES_SALA',
                                                                  'ESPECIALES', 'RESULTADOS_SENADO')}
        with open(rutas['SALIDA'], 'w') as f:
            json.dump({'legislatura': 374}, f)
        if manual:
            with open(rutas['CITACIONES_SENADO'], 'w') as f:
                json.dump({'leido': manual, 'sesiones': [{'fecha': '2027-01-04', 'horario': '10:00', 'organo': 'Manual'}]}, f)
        with mock.patch.multiple(G, URGENCIAS=A.SALIDA, **rutas):
            G.principal()
        with open(rutas['SALIDA'], encoding='utf-8') as f:
            return json.load(f), G.leer_json(rutas['RESULTADOS_SENADO'], {})

    def test_cada_fuente_muestra_su_hora_de_lectura(self):
        for i, (url, nombre) in enumerate(((G.URL_SENADO_CITACIONES, 'senado_citaciones.html'), (SC.URL_ULTIMAS_SESIONES, 'senado_ultimas_sesiones.html'),
                                           (SC.URL_PLAZOS_INDICACIONES, 'senado_plazos_indicaciones.html'))):
            self.copiar(url, fixture(nombre), f'2026-12-28T07:3{i}-03:00')
        d, resultados = self.correr_agenda()
        f = d['fuentes']
        self.assertEqual([f[k]['consultado'] for k in ('senado', 'resultados_senado', 'plazos_indicaciones')],
                         ['2026-12-28T07:30', '2026-12-28T07:31', '2026-12-28T07:32'])
        self.assertEqual(f['senado']['estado'], 'ok')
        self.assertTrue([s for s in d['sesiones'] if s['camara'] == 'Senado' and s['boletines']])
        self.assertEqual(resultados['actualizado'], '2026-12-28T07:31-03:00')

    def test_citaciones_del_senado_gana_la_mas_reciente(self):
        self.copiar(G.URL_SENADO_CITACIONES, fixture('senado_citaciones.html'))
        self.assertEqual(self.correr_agenda('2026-12-28T09:00')[0]['fuentes']['senado']['estado'], 'asistida')
        self.assertEqual(self.correr_agenda('2026-12-27T09:00')[0]['fuentes']['senado']['estado'], 'ok')


class Camara(ConCopias):
    def correr_camara(self, citaciones=None, resultados=None, vacia=False):
        rutas = {'CITACIONES': os.path.join(self.dir, 'c.json'), 'RESULTADOS': os.path.join(self.dir, 'r.json')}
        for ruta, previo in zip(rutas.values(), (citaciones, resultados)):
            with open(ruta, 'w') as f:
                json.dump(previo or {}, f)
        for pagina, semanas in (('citaciones', (49, 50)), ('resultados', (48, 49))):
            for n in semanas:
                html = '' if vacia else fixture(f'camara_{pagina}_2026-49.html').decode()
                self.copiar(f'{C.BASE}{pagina}_semana.aspx?prmSemana=2026-{n}', html.encode(), f'2026-12-28T07:{n}-03:00')
        with mock.patch.multiple(C, **rutas):
            salida = C.principal(hoy=dt.date(2026, 12, 2), copias=True)
        return salida, G.leer_json(rutas['CITACIONES'], {}), G.leer_json(rutas['RESULTADOS'], {})

    def test_usa_las_copias_con_su_hora(self):
        salida, c, r = self.correr_camara()
        self.assertEqual((salida, c['leido'], r['actualizado']), (0, '2026-12-28T07:49', '2026-12-28T07:48'))
        self.assertTrue(c['sesiones'] and r['resultados'])

    def test_no_pisa_una_carga_posterior_del_panel(self):
        # El panel anota «leido» en hora de Chile y «actualizado» en UTC: 10:30 UTC son las 07:30 en Chile, antes de la copia.
        manual = {'leido': '2026-12-28T09:00', 'cargado_por': 'x', 'sesiones': []}
        _, c, r = self.correr_camara(manual, {'actualizado': '2026-12-28T10:30', 'cargado_por': 'x', 'resultados': []})
        self.assertEqual((c, r['cargado_por']), (manual, 'scraper'))
        _, _, r = self.correr_camara(None, {'actualizado': '2026-12-28T12:00', 'cargado_por': 'x', 'resultados': []})
        self.assertEqual(r['cargado_por'], 'x')

    def test_lectura_vacia_conserva_lo_anterior(self):
        previo = {'leido': '2026-12-23T06:07', 'sesiones': [{'fecha': '2026-12-22'}]}
        salida, c, _ = self.correr_camara(previo, vacia=True)
        self.assertEqual((salida, c), (1, previo))


if __name__ == '__main__':
    unittest.main()
