from tempfile import TemporaryDirectory
from pathlib import Path
from unittest import TestCase, main
from piloto import guard
class GuardTest(TestCase):
    def test_perfil_permitido(self):
        with TemporaryDirectory() as d:
            guard('melissa', Path(d), 'PERGUNTA')
    def test_terceiro_perfil_e_quarto_turno_bloqueados(self):
        with TemporaryDirectory() as d:
            with self.assertRaises(RuntimeError):
                guard('terceiro', Path(d), 'PERGUNTA')
            with self.assertRaises(RuntimeError):
                guard('melissa', Path(d), 'QUARTA')
    def test_pausa_bloqueia_proximo_turno(self):
        with TemporaryDirectory() as d:
            p=Path(d); (p/'PAUSAR').touch()
            with self.assertRaisesRegex(RuntimeError, 'Pausa'):
                guard('daizen', p, 'PARECER')
if __name__=='__main__':
    main()
