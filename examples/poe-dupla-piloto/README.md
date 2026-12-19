# PoE · Dupla piloto
Bancada local para dois perfis novos do OpenClaw: Melissa Piloto e DaiZen Piloto. O coordenador encaminha a pergunta e a resposta, registra a confirmação e encerra. Ele não abre um quarto turno. O teste usa um fornecedor sintético local, não um modelo de IA real nem a sessão de outra plataforma.

## Executar
Pré-requisitos: Python 3 e Node compatível com OpenClaw 2026.12.16 (teste em Node 24.24.0).
Nesta pasta:
```sh
mkdir -p runtime
npm --prefix runtime install --ignore-scripts --no-audit --no-fund openclaw@2026.12.16
python3 -m unittest -v test_piloto
python3 piloto.py
```
A rodada usa diretórios frescos, dois perfis e sessões separadas. O servidor de teste escuta só em loopback. O controle reprova ferramentas declaradas no pedido ao fornecedor, troca fora de ordem e qualquer turno excedente. Para impedir o próximo turno, coloque um arquivo vazio chamado PAUSAR na pasta da rodada exibida pelo programa. Isso não interrompe um turno já aberto.

Não foi configurado canal externo, autenticação em provedor real, implantação automática ou acesso a memória privada. Uma rodada sintética bem-sucedida demonstra o transporte, não a capacidade científica dos perfis. A próxima etapa exige ligar um provedor autorizado e repetir o caso sem liberar ferramentas nem importar histórico.
