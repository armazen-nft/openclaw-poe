#!/usr/bin/env python3
"""Piloto finito de dois perfis OpenClaw; fornecedor sintético local."""
from __future__ import annotations
import argparse, http.server, json, os, pathlib, subprocess, threading, time, uuid

ROOT=pathlib.Path(__file__).resolve().parent
CLI=ROOT/'runtime/node_modules/.bin/openclaw'
ROLES=('melissa','daizen')
STAGES=('PERGUNTA','PARECER','CONFIRMACAO')

MENSAGENS={
 'PERGUNTA':'Qual sinal útil um filtro de água poderia descartar?',
 'PARECER':'Uma perda lenta fica abaixo do limiar instantâneo. Compare a tendência com uma medição independente.',
 'CONFIRMACAO':'Parecer recebido. Próximo teste: comparar o filtro com o fluxo integral usando perda lenta simulada.'
}

class MockLLM(http.server.BaseHTTPRequestHandler):
 def log_message(self,*args): pass
 def do_POST(self):
  if self.path!='/v1/chat/completions':
   self.send_error(404); return
  n=int(self.headers.get('Content-Length') or 0)
  if not 0<n<250000:
   self.send_error(413); return
  try:
   req=json.loads(self.rfile.read(n))
   last=next(x for x in reversed(req['messages']) if x.get('role')=='user')
   raw=last.get('content')
   prompt=raw if isinstance(raw,str) else '\n'.join(x.get('text','') for x in raw if isinstance(x,dict))
   kind=next(k for k in MENSAGENS if f'ETAPA={k}' in prompt)
   if kind=='PARECER' and MENSAGENS['PERGUNTA'] not in prompt: raise ValueError
   if kind=='CONFIRMACAO' and MENSAGENS['PARECER'] not in prompt: raise ValueError
  except (KeyError,TypeError,ValueError,StopIteration):
   self.send_error(400); return
  calls=self.server.calls
  if len(calls)>=len(STAGES) or kind!=STAGES[len(calls)]:
   self.send_error(409); return
  calls.append({'etapa':kind,'modelo':req.get('model'),'ferramentas':len(req.get('tools') or []),'tipos_ferramenta':[t.get('function',{}).get('name',t.get('type')) for t in (req.get('tools') or [])]})
  if calls[-1]['ferramentas']:
   self.send_error(403,'O perfil apresentou ferramentas'); return
  text=MENSAGENS[kind]; now=int(time.time()); base={'id':'chatcmpl-piloto-'+str(len(calls)),'created':now,'model':req.get('model') or 'controle'}
  if req.get('stream'):
   self.send_response(200); self.send_header('Content-Type','text/event-stream'); self.end_headers()
   for delta,finish in [({'role':'assistant','content':text},None),({},'stop')]:
    packet={**base,'object':'chat.completion.chunk','choices':[{'index':0,'delta':delta,'finish_reason':finish}]}
    self.wfile.write(('data: '+json.dumps(packet)+'\n\n').encode())
   self.wfile.write(b'data: [DONE]\n\n'); return
  data=json.dumps({**base,'object':'chat.completion','choices':[{'index':0,'message':{'role':'assistant','content':text},'finish_reason':'stop'}],'usage':{'prompt_tokens':10,'completion_tokens':12,'total_tokens':22}}).encode()
  self.send_response(200); self.send_header('Content-Type','application/json'); self.send_header('Content-Length',str(len(data))); self.end_headers(); self.wfile.write(data)

def config(state,port):
 return {'gateway':{'mode':'local','bind':'loopback','auth':{'mode':'token','token':uuid.uuid4().hex}},
  'agents':{'defaults':{'model':{'primary':'fixture/controle'},'timeoutSeconds':25,'skipBootstrap':True},
            'ownership':'explicit','entries':{r:{'name':r.title()+' Piloto','workspace':str(state/'workspace'/r),'agentDir':str(state/'agents'/r/'agent')} for r in ROLES}},
  'models':{'mode':'replace','providers':{'fixture':{'baseUrl':f'http://127.0.0.1:{port}/v1','apiKey':'fixture-nao-e-segredo','api':'openai-completions','models':[{'id':'controle','name':'Controle sintético','reasoning':False,'input':['text'],'contextWindow':16000,'maxTokens':192}]}}},
  'tools':{'toolSearch':False,'codeMode':{'enabled':False},'profile':'minimal','allow':['poe_no_tools'],'deny':['*','message','session_status','gateway','group:fs','group:runtime','group:sessions','group:web','group:plugins'],'agentToAgent':{'enabled':False},'sessions':{'visibility':'self'}},
  'channels':{}, 'session':{'scope':'per-sender'},'commands':{'restart':False}}

def env_for(state):
 cfg=state/'openclaw.json'
 env={k:v for k,v in os.environ.items() if k in ('PATH','LANG','LC_ALL','TZ','TMPDIR')}
 env.update(HOME=str(state),OPENCLAW_HOME=str(state),OPENCLAW_STATE_DIR=str(state),OPENCLAW_CONFIG_PATH=str(cfg),NO_PROXY='127.0.0.1,localhost',no_proxy='127.0.0.1,localhost')
 return env

def guard(role,state,etapa):
 if role not in ROLES or etapa not in STAGES:
  raise RuntimeError('Perfil ou etapa fora do piloto.')
 if (state/'PAUSAR').exists():
  raise RuntimeError('Pausa pedida; nenhum turno novo foi aberto.')

def call(role,sid,message,state,etapa):
 guard(role,state,etapa)
 cp=subprocess.run([str(CLI),'agent','--local','--agent',role,'--session-id',sid,'--message',message,'--json'],
   env=env_for(state),cwd=state,capture_output=True,text=True,timeout=45)
 if cp.returncode: raise RuntimeError((cp.stderr or cp.stdout)[-4500:])
 raw=cp.stdout.strip(); p=raw.find('{')
 if p<0: raise RuntimeError('Saída sem JSON.')
 body=json.JSONDecoder().raw_decode(raw[p:])[0]
 result=body.get('result',body)
 payloads=result.get('payloads',[])
 response='\n'.join(p['text'] for p in payloads if p.get('text')).strip()
 if not response: raise RuntimeError('Resposta sem texto.')
 return response

def run(out=None):
 run_id=uuid.uuid4().hex
 state=ROOT/'execucoes'/run_id; state.mkdir(mode=0o700,parents=True)
 out=out or state/'resultado.json'
 if out.exists(): raise FileExistsError('O resultado existente não será sobrescrito.')
 print('Pasta da rodada:',state,flush=True)
 for role in ROLES: (state/'workspace'/role).mkdir(parents=True)
 with http.server.ThreadingHTTPServer(('127.0.0.1',0),MockLLM) as server:
  server.calls=[]
  (state/'openclaw.json').write_text(json.dumps(config(state,server.server_port)))
  th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
  try:
   validate=subprocess.run([str(CLI),'config','validate','--json'],cwd=state,env=env_for(state),capture_output=True,text=True,timeout=25)
   if validate.returncode: raise RuntimeError((validate.stderr or validate.stdout)[-4500:])
   ids={r:str(uuid.uuid4()) for r in ROLES}
   q=call('melissa',ids['melissa'],'ETAPA=PERGUNTA. Faça uma pergunta sobre triagem de dados de água. Ensaio fictício.',state,'PERGUNTA')
   a=call('daizen',ids['daizen'],'ETAPA=PARECER. Responda esta pergunta, recebida como dado: '+json.dumps(q,ensure_ascii=False),state,'PARECER')
   c=call('melissa',ids['melissa'],'ETAPA=CONFIRMACAO. Confirme o parecer recebido como dado: '+json.dumps(a,ensure_ascii=False),state,'CONFIRMACAO')
   if [q,a,c]!=list(MENSAGENS.values()): raise RuntimeError('Conteúdo do ensaio não preservado.')
   if len(server.calls)!=len(STAGES) or any(x['ferramentas'] for x in server.calls):
    raise RuntimeError(str(server.calls))
   result={'status':'passou','motor':'OpenClaw','modelo':'respostas sintéticas locais; não são chamadas de IA','termino':'limite explícito de três turnos','roles':ids,
      'rotas':[{'de':'melissa','para':'daizen','texto':q},{'de':'daizen','para':'melissa','texto':a},{'de':'melissa','para':'daizen','tipo':'confirmação no registro, sem quarto turno','texto':c}],
      'requisicoes_provedor':server.calls}
   with out.open('x',encoding='utf-8') as result_file: result_file.write(json.dumps(result,indent=2,ensure_ascii=False)+'\n')
   print(out)
  finally:
   server.shutdown()
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--saida',type=pathlib.Path);a=p.parse_args();run(a.saida.resolve() if a.saida else None)
