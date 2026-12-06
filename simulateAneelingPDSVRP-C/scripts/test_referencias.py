"""Referencias auditadas, origem e gaps sem modificar recordes do algoritmo."""
import contextlib
import io
import unittest
from executar_benchmark import catalogo, Registro, mostrar
from preparar_literatura import construir_catalogo

class ReferenciasTests(unittest.TestCase):
    def test_catalogo_reproduzivel_e_17_ubs_fortalecidos(self):
        generated,_=construir_catalogo()
        disk=catalogo();values={(r['instance'],int(r['trucks'])):float(r['ub']) for r in disk}
        self.assertEqual(len(values),180)
        self.assertEqual(sum(int(r['proven']) for r in disk),60)
        self.assertEqual(sum(float(r['ub'])<float(r['original_ub']) for r in disk),17)
        self.assertEqual(values,{(r['instance'],r['trucks']):float(r['ub']) for r in generated})
        for key,value in ((('101-r-c',2),116),(('144-rc-c',5),72),(('200-r-e',2),200),
                          (('91-r-c',2),120),(('67-c-c',3),48),(('103-rc-c',2),120)):
            self.assertEqual(values[key],value)
        for r in disk:
            self.assertLessEqual(float(r['ub']),float(r['original_ub']))
            self.assertLessEqual(int(r['source_trucks']),int(r['trucks']))
            self.assertTrue(r['source_url'].startswith('https://'))

    def test_origem_e_gap_usam_nova_referencia(self):
        registry=Registro()
        entry=registry.data['101-r-c_s2']
        self.assertEqual(entry['literature_ub'],116)
        self.assertEqual(entry['reference_original_ub'],152)
        self.assertEqual(entry['reference_source_trucks'],1)
        self.assertEqual(entry['reference_kind'],'public_validated_certificate')
        out=io.StringIO()
        with contextlib.redirect_stdout(out):mostrar(entry,execucao=dict(makespan=110,seconds=1))
        cells=out.getvalue().split()
        self.assertEqual(cells[2],'116.000000')
        self.assertEqual(cells[3],'110.000000')
        self.assertAlmostEqual(float(cells[4]),100*(110-116)/116,places=3)
        self.assertEqual(registry.data['144-rc-c_s5']['reference_source_trucks'],4)
        self.assertEqual(registry.data['144-rc-c_s5']['reference_kind'],'published')
        for s in (3,4,5):self.assertFalse(registry.data[f'126-rc-e_s{s}']['literature_comparable'])
