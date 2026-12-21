import tempfile
import uuid
import unittest
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import servidor as app


class TesteFila(unittest.TestCase):
    def setUp(self):
        banco = app.BANCO
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.addCleanup(setattr, app, "BANCO", banco)
        app.BANCO = Path(pasta.name) / "teste.sqlite3"
        app.preparar()

    a, b = str(uuid.uuid4()), str(uuid.uuid4())

    def chamar(self, sessao=a):
        return app.alterar("/api/chamar", {"aluno": "Aluno Teste", "sessao": sessao})

    def test_ordem_e_historico(self):
        primeiro = self.chamar()
        segundo = self.chamar(self.b)
        self.assertEqual([c["id"] for c in app.listar()["ativos"]], [primeiro["id"], segundo["id"]])
        self.assertNotIn("sessao", app.listar()["ativos"][0])
        with self.assertRaises(app.Erro):
            app.alterar("/api/cancelar", dict(segundo, sessao=self.a))
        self.assertEqual(app.alterar("/api/estado", {"sessao":self.b})["id"], segundo["id"])
        app.alterar("/api/atender", primeiro)
        app.alterar("/api/concluir", primeiro)
        app.alterar("/api/cancelar", dict(segundo, sessao=self.b))
        app.preparar()
        self.assertFalse(app.listar()["ativos"])
        self.assertEqual({c["estado"] for c in app.listar()["historico"]},
                         {"cancelado", "concluido"})
        self.chamar()

    def test_mesma_sessao_simultaneo(self):
        def tentar(_):
            try:
                self.chamar()
                return 201
            except app.Erro as e:
                return e.codigo
        with ThreadPoolExecutor(2) as grupo:
            self.assertEqual(sorted(grupo.map(tentar, [1, 2])), [201, 409])

    def test_transicoes(self):
        pedido = self.chamar()
        with self.assertRaises(app.Erro):
            app.alterar("/api/concluir", pedido)
        app.alterar("/api/atender", pedido)
        with self.assertRaises(app.Erro):
            app.alterar("/api/cancelar", dict(pedido, sessao=self.a))

    def test_presencas(self):
        self.addCleanup(app.presencas.clear)
        with patch("servidor.time.monotonic", return_value=100) as relogio:
            app.registrar("um", self.a, "Ana Silva")
            app.registrar("um", self.a, "Ana Silva")
            app.registrar("dois", self.b, "Ana Silva")
            lista = app.listar()["conectados"]
            self.assertEqual(len(lista), 2)
            self.assertNotIn("sessao", lista[0])
            self.assertFalse(app.listar()["historico"])
            ref = lista[0]["ref"]
            pedido = app.iniciar_presencial(ref)
            self.assertEqual(app.listar()["conectados"][0]["estado"], "atendendo")
            with self.assertRaises(app.Erro):
                app.iniciar_presencial(ref)
            relogio.return_value = 190
            self.assertFalse(app.listar()["conectados"])
            self.assertEqual(app.listar()["ativos"][0]["id"], pedido["id"])
            with self.assertRaises(app.Erro):
                app.iniciar_presencial(lista[1]["ref"])

    def test_duas_sessoes_mesma_extensao(self):
        self.addCleanup(app.presencas.clear)
        with patch("servidor.time.monotonic", return_value=100) as relogio:
            app.registrar("um", self.a, "Ana Silva")
            ref = app.listar()["conectados"][0]["ref"]
            app.registrar("um", self.b, "Bia Silva")
            app.registrar("um", self.a, "Ana Silva")
            pessoas = app.listar()["conectados"]
            self.assertEqual([p["aluno"] for p in pessoas], ["Ana Silva","Bia Silva"])
            self.assertEqual(pessoas[0]["ref"],ref)
            app.iniciar_presencial(ref)
            self.assertEqual([p["estado"] for p in app.listar()["conectados"]], ["atendendo","livre"])
            relogio.return_value = 180
            app.registrar("um", self.b, "Bia Silva")
            relogio.return_value = 191
            self.assertEqual([p["aluno"] for p in app.listar()["conectados"]], ["Bia Silva"])
            with self.assertRaises(app.Erro):
                app.iniciar_presencial(ref)

    def test_entrada(self):
        with self.assertRaises(app.Erro):
            self.chamar("invalida")
        with self.assertRaises(app.Erro):
            app.alterar("/api/chamar", {"aluno": "   ", "sessao": self.a})


if __name__ == "__main__":
    unittest.main()
