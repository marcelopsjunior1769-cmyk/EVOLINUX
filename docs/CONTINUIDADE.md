# Continuidade — 9 de novembro de 2026

## Checkpoint anterior às edições

Não havia instruções AGENTS.md localizadas na pasta ou nos diretórios examinados.
`.agents` e `.codex` estavam vazios. `.git` também estava vazia: não há repositório
Git utilizável. O estado integral anterior às edições (inclusive alterações do
usuário, capturas e caches existentes) foi arquivado, exceto os quatro diretórios
vazios/reservados `.git`, `.agents`, `.codex`, `.aws`:

- `checkpoints/before-backend-20261109.tar.gz`
- SHA-256: `271f3298eeaf98b293949948a8cf68ccdca82a28970ae5eccb46ee8c60e8c386`
- Outra cópia em `/tmp/evolinux-checkpoints/`.

Para recuperar, extrair em outra pasta vazia, sem substituir este desenvolvimento.
Capturas anteriores e o WAV de referência não foram modificados.

## Etapa 11 — backend de evidências e hipótese EVO16

Implementado:

- `hardware.Control` preserva índice e interface ALSA, permissões de leitura/escrita
  anunciadas e limites/step inteiros, inclusive INTEGER64. Atributo `writable` é
  metadado; o handle continua SND_CTL_READONLY. Não foi adicionada função de escrita.
- `backend.py`: CLI sem Tk para coletar os backends reais existentes e proc/sysfs.
  Registra erros separadamente, tempos, hashes e bytes dos descritores, configuração
  ativa e inventário das extensões UAC2. Revalida dispositivo/configuração depois
  de ler proc/sysfs. Não promete atomicidade entre fontes nem confirma conectores.
  Descritores com o mesmo bConfigurationValue aparecem em instâncias distintas;
  a coleta preserva o ordinal e não deduz que existe um seletor de configuração novo.
- Comparador de amixer por interface/nome/índice, independente de numid e ordem.
  Distingue alterações de valores, metadados e controles adicionados/removidos.
  Exportação inclui hashes dos dois arquivos e nunca sobrescreve arquivo existente.
- `evo16_protocol.py`: codec offline de endereçamento candidato para Phantom das
  oito entradas analógicas, validação estrita e decodificação de respostas históricas.
  Não há transporte USB, polling Phantom, ativação, inferência por ALSA ou executor.
  Os campos são explicitamente não verificados localmente e não executáveis.
  Não se copiou código de detach/reset/claim/configuração de projetos externos.

Uso a partir da raiz:

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3 -m evolinux.backend collect --output /tmp/evo-leitura-nova.json
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3 -m evolinux.backend compare comparacao-volume-OV1oP1/antes.txt comparacao-volume-OV1oP1/depois.txt
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## Leituras realizadas e testes

Acesso real somente leitura: USB `2708:000a`, placa ALSA 1 correlacionada por
ancestralidade sysfs, bcdDevice `0130`, bConfigurationValue `1`.
`/proc/asound/card1/usbmixer` e `stream0` acessíveis. Playback/Capture estavam Stop,
com formatos anunciados de 24 canais. Isso não prova nível físico nem roteamento.
A extensão 58/24 canais existe nos descritores da configuração de valor 1;
a presença não comprova significado de seletores ou formato do protocolo.

ALSA CTL não pôde abrir a placa porque `/dev/snd` não está exposto neste processo.
PipeWire recusou `pw-dump` com `Operation not permitted`. Não se alteraram permissões
nem se tentou contornar isolamento. Os dois erros estão na coleta, sem valores
inventados. A mensagem inicial de que só haveria capturas foi corrigida após
verificar que proc/sysfs estão acessíveis.

`docs/stage11-evidence/leitura-20261109.json` contém a coleta desta sessão; ao reabrir,
é histórica. `comparacao.json` encontrou os mesmos controles nos arquivos fornecidos.
A pergunta sobre ter havido mudança física entre as duas coletas permanece pendente;
nenhuma mudança foi presumida. Igualdade de controles não demonstra silêncio.

138 testes executados: 125 passaram, 13 testes gráficos ignorados por display
indisponível. Registro em `docs/stage11-evidence/tests.txt`. Novos testes cobrem
índice/faixa/permissões ALSA, comparação de uma posição sem perder vizinhas,
numid variável, metadados, erros/desconexão, proteção contra sobrescrita,
seleção de descritores UAC2 ativos, entradas Phantom 1–8 e rejeição de respostas
inválidas. A inicialização ctypes também foi exercitada contra libasound real.

## Pesquisa e limites

A [documentação oficial do mixer EVO16](https://docs.audient.com/evo16/evo-mixer-routing/)
confirma roteamento Main/Cue/DAW THRU e controle remoto de Phantom por entrada.
DAW THRU ignora o mixer e o controle de volume daquele destino; não é solução de
controle de nível por si só. O nome ALSA Analogue 5 não resolve essa matriz.

O [manual de entradas](https://docs.audient.com/evo16/input-controls-smartgain/)
descreve seleção, vínculo estéreo, Phantom e exclusão com Instrument. Não publica
protocolo USB. Estado de vínculo/Instrument ainda não pode ser lido pelo EvoLinux.

A [referência do autor de evo16-API-web](https://github.com/djenttleman/evo16-API-web/blob/main/README.md)
identifica explicitamente `2708:000a` e relata Phantom na EU58, com canal zero-based,
quatro bytes e seletor zero. É evidência de engenharia reversa, não documentação
Audient nem validação no equipamento desta sessão. Somente o codec correspondente
foi implementado. Os fontes service.py e helper C não puderam ser recuperados nesta
sessão; não se alega revisão deles. Não extrapolar isso para volume ou roteamento.

A [biblioteca EVO8](https://github.com/felixbeuermann/audient-evo-python)
explicita falta de teste EVO16. Não usar seus comandos como substituto de evidência.
O exemplo audient-evo-linux-tools contém detach/reset e ignora o parâmetro de canal
na função Phantom; não foi executado nem incorporado.

## Próximo impedimento concreto

Oito saídas e Phantom reais ainda não estão operacionais. Antes de qualquer escrita:

1. Obter leitura CTL/PipeWire no contexto de sessão com acesso já existente e
   correlacionar com o inventário USB. O comando collect acima já está implementado.
2. Validar protocolo EVO16 por tráfego registrado do aplicativo oficial, incluindo
   entrada selecionada, estados anterior/posterior, vínculo estéreo e Instrument.
   Para as saídas, registrar separadamente rota e nível; EU58 não resolve saídas.
   Capturas passivas offline podem ser analisadas sem executar comandos candidatos.
3. Só após evidência suficiente preparar teste com identidade, entrada/jack exato,
   valor anterior/desejado, equipamento conectado, limites e restauração. Pedir
   confirmação específica antes de áudio, volume, rota ou Phantom. Não há ação de
   escrita pronta/autorizada nesta sessão; um candidato público não a habilita.

Não reiniciar/desconectar driver, alterar firmware, varrer seletores ou tentar
comandos desconhecidos. Todos os bloqueios de reprodução e escrita existentes
permanecem. Nenhum botão simulado novo foi acrescentado. A GUI existente continua
usando seus backends; a coleta nova é acessível pela CLI acima.

## Etapa 12 — fontes públicas, decodificação e interpretação offline

Trabalho realizado em `Documentos/CODEX/EVOLINUX-0.5.1`, preservando capturas,
alterações anteriores, GUI e bloqueios. Checkpoint adicional de src/tests/docs e
pyproject antes das edições: `checkpoints/before-public-research-20261109.tar.gz`,
SHA-256 `88f9db79d027f990657949267dec7b16fa5644a64e3cc7f013e55475e1d70826`.
Há também cópia em `/tmp/evolinux-before-public-research.tar.gz`. Não extrair sobre
o desenvolvimento atual. A pasta continua sem repositório Git utilizável.

O ZIP `Downloads/evo16-referencias-github.zip` foi examinado e os sete hashes
SHA-256/Git blob da proveniência conferidos. Serviço Python e helper C agora
**foram recuperados e inspecionados**, superando a limitação da etapa 11.
Serviço e protocolo também foram consultados no commit público
`f01fcf3fb5db8bab090fcf7a75333c70ba023102`. Nenhum código externo foi executado.

Pesquisa ampliada para forks evoctl, biblioteca EVO8, ferramentas ALSA EVO4/EVO8,
issues e comentários dos autores, driver ALSA atual, UCM e documentação oficial
Audient/PipeWire. O registro completo de fontes, versões/blobs, modelo/OS/firmware,
licenças, divergências e grau de evidência está em
[PESQUISA-PUBLICA-EVO16.md](PESQUISA-PUBLICA-EVO16.md).
Resultados brutos e hashes estão em `stage12-evidence/`.

Implementado:

- `evo16_protocol.py`: candidatos de leitura estritamente delimitados a main
  EU54 CS18 canal 0/2 bytes e Phantom/link/Instrument EU58. Codec Q8.8 signed
  little-endian, booleanos estritos e flags DI EVO16 com bytes preservados.
  Instrument limitado aos preamps locais 1–2; Phantom/link limitados a 1–8.
  Não há transporte nem executor. Erro, identidade incorreta ou comprimento
  efetivo errado resultam em desconhecido, nunca OFF ou zero. Decodificação
  válida permanece histórica e candidata, não validação física.
- `evidence.py`: interpreta coleta JSON e correlaciona sink PipeWire com USB,
  placa e device.id da captura; sem fixar numeração. Preserva portas playback,
  Props e controles ALSA por índice/interface/vetor, erros por fonte e limites
  da interpretação. Não confunde monitor/capture com reprodução.
- `backend.py`: comandos offline `inspect-capture` e `read-proposal`, com saída
  exclusiva que recusa sobrescrita. Proposta enumera 19 leituras finitas,
  IN/GET_CUR, timeout de 1000 ms e pré-requisitos, sem abrir dispositivos.
- `tests/test_public_evidence.py`: regressões de endereçamento, signed Q8.8,
  respostas curtas/erros, flags, limites por modelo, IDs dinâmicos, interpretação
  da coleta real e proteção contra execução/sobrescrita.

Uso offline, a partir da raiz (escolher saída nova se já existir):

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3 -m evolinux.backend inspect-capture coleta-terminal-20261109-004844.json
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3 -m evolinux.backend read-proposal
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3 -m unittest discover -s tests -v
```

A coleta do terminal do usuário registra ALSA e PipeWire sem erros, diferentemente
do contexto restrito da etapa 11. Ela foi **lida como arquivo**, sem nova coleta
real: USB 2708:000a, bcdDevice 0130, configuração 1; 24 portas de reprodução AUX;
48 controles Analogue 5 Volume, índices 0–23 com seis valores e 24–47 com quatro.
Não são oito controles de jack identificados. Zero nos vetores não demonstra
silêncio ou Phantom OFF. A coleta não é atômica e não comprova firmware 1.30.
Análise com hash da entrada: `stage12-evidence/terminal-analysis.json`.
Proposta revisável: `stage12-evidence/read-proposal.json`.

Validação final: **146 testes, 133 passaram e 13 gráficos ignorados por ausência
de display**; registro em `stage12-evidence/tests.txt`. A primeira execução do
teste novo esperava 24 controles; a inspeção da coleta mostrou 48 (dois vetores
distintos), e a expectativa foi corrigida sem descartar controles. A execução
final passou. As duas CLIs offline também produziram seus artefatos sem I/O real.

Impedimento técnico restante:

1. Oito saídas: os canais host estão expostos, mas falta confirmar matriz interna,
   destino físico e nível de cada jack. Main EU54 não resolve oito volumes; Cue
   continua sem mapa comprovado. PipeWire loopback permite separação no host,
   mas não demonstra ou configura a rota interna. Nada foi instalado/ativado.
2. Phantom por entrada: protocolo tem implementação pública EVO16/macOS e relato
   físico externo, mas o efeito do vínculo sobre Phantom não foi medido pelo
   autor. Falta leitura local confiável de Phantom/link/Instrument e autorização
   específica para qualquer escrita. EVO8 usa flags DI diferentes da EVO16.
3. Transporte: usbfs class/interface exige posse da interface no código Linux
   consultado. O fork letrich relata concorrência com áudio em EVO8 via módulo
   ligado à interface DFU 3, não EVO16; seu helper genérico aceita OUT e não foi
   incorporado. O driver ALSA 7.4-rc2 inspecionado tem perfil EVO4, sem EVO16.
   A bridge somente leitura antiga da cópia 0.3.1 não permite main/CS3/CS4 em sua
   allowlist; não foi alterada nem carregada. Não existe transporte novo pronto
   para executar a proposta desta etapa.

Próximo trabalho delimitado: preparar transporte Linux somente leitura, com
allowlist, comprimento efetivo, referências/PM/desconexão e identidade revalidada;
depois fazer a preparação e pedir autorização específica para teste real. Capturas
passivas existentes do aplicativo oficial podem ser analisadas offline desde já.
Nenhum detach/reset/claim, troca de firmware/driver, alteração de permissões,
reprodução, volume, rota, Phantom ou comando USB público foi executado nesta etapa.

## Etapa 13 — transporte de leitura preparado e integrado

Implementada CLI `python3 -m evolinux.backend read-controls --output NOVO.json`,
com integração aos codecs da etapa 12. Bridge antiga 0.3.1 foi lida e adaptada
em `kernel/evo16_readonly.c` e `include/evo16_bridge_uapi.h`; ABI 2. A allowlist
antiga ampla foi substituída exclusivamente pelas 19 consultas documentadas:
main EU54 CS18; Phantom/link EU58 CS0/3 entradas 1–8; Instrument CS4 entradas 1–2.
IN/GET_CUR, interface 0, configuração 1 e timeout 1000 ms fixos no kernel.
Não se implementou libusb: usbfs exige posse da interface ocupada por ALSA.
A bridge usa usbcore sem bind/claim/detach e preserva snd-usb-audio; serializa
clientes próprios, mas não os controles concorrentes de ALSA. Coexistência
arquitetural preparada, ainda não validada fisicamente na EVO16.

Cliente em `src/evolinux/evo16_readonly.py`: identidade/descritores/interface antes
e depois, bcdDevice/configuração revalidados também pelo módulo, tamanho efetivo
e bytes hex recebidos registrados, erros sempre unknown/null. Falha ao final
na identidade invalida todos os valores. Respostas decodificadas continuam
candidatas históricas e não demonstram mapa físico. Sem escrita, reprodução,
varredura, mudanças de permissão ou carregamento automático.

Verificação: módulo compilado com os headers do kernel instalado
7.0.0-42-generic; log `stage13-evidence/build.txt`. Avisos de identificação do
compilador/pahole e ausência de BTF registrados; geração do .ko concluída.
152 testes offline: 139 passaram, 13 gráficos ignorados por falta de display;
log `stage13-evidence/tests.txt`. Novos testes cobrem as 19 leituras, integração
Q8.8/flags, timeout, truncamento com bytes preservados, módulo ausente, mudança
de identidade e layout/ioctl ABI 2. Não houve insmod nem leitura USB real nesta
etapa. O primeiro resultado real ainda depende da execução no terminal normal.

Comandos de compilação, carregamento manual e leitura estão em
[LEITURA-REAL-EVO16.md](LEITURA-REAL-EVO16.md). O nó root 0600 exige sudo; não há
regra udev nem instalação persistente. Próximo passo: executar esses comandos,
conservar JSON/erros e confrontar valores candidatos com painel/app e firmware
confirmado. Main não representa oito volumes independentes; mapeamento físico
continua pendente. Os bloqueios existentes permanecem.


## Revisão da etapa 13 — caminho sysfs corrigido

Corrigido o caminho da interface AudioControl no cliente: interfaces são filhas
do dispositivo resolvido em /sys/devices, não irmãs. Acrescentados cinco testes
de regressão. Módulo C e UAPI preservados. Revisão, resultados e limites em
[REVISAO-ETAPA13-20261109.md](REVISAO-ETAPA13-20261109.md). A revisão não carregou
módulo nem enviou USB. Próximo passo: primeira coleta manual read-controls e
conferência das respostas candidatas; escrita e reprodução continuam bloqueadas.


## Etapa 14 — leitura de Phantom na GUI e teste manual 3/4

O operador confirmou ter ligado Phantom nas entradas 3 e 4 e depois desligado
somente a 4 no painel. Os resumos USB recebidos acompanharam a mudança:
3/4 = 01000000/01000000, depois 01000000/00000000. O desligamento final da 3
foi relatado pelo usuário, sem nova coleta. Isso valida a comparação de leitura
3/4 neste equipamento; não valida escrita ou todas as entradas. Os JSONs
integrais desses testes não foram recebidos aqui. A fixture registra trechos
transcritos, e os envelopes de teste são explicitamente sintéticos.

Implementada a aba Phantom • leitura, com importação de read-controls e consulta
pontual explícita no modo --real. Capturas importadas permanecem históricas.
O cliente de leitura, bridge, codecs e bloqueios existentes foram preservados.
O botão de escrita continua desabilitado. Não houve escrita USB ou reprodução.
A GUI normal pode não acessar o nó root/0600: nesse caso importa o JSON coletado
no terminal. Não há sudo, carregamento de módulo nem alteração de permissões
automáticos; não se recomenda abrir a GUI inteira como root.

Suíte disponível: 163 testes executados, 145 passaram, 18 ignorados
(17 gráficos por display indisponível; um por captura ausente). O módulo
test_backend.py, com 11 testes, não foi coletado por ausência de antes.txt/depois.txt.
A primeira tentativa completa identificou esses arquivos ausentes e um problema
novo de fechamento de uma Application parcialmente construída, já corrigido.
A conferência visual permanece pendente. Detalhes em PHANTOM-LEITURA-GUI.md.

## Etapa 15 — primeiro caminho até a mesa: transporte delimitado preparado

Checkpoint integral antes de editar, excluindo checkpoints e diretórios reservados:
`checkpoints/evolinux-before-output-test-20261109.tar.gz`, cópia em /tmp,
SHA-256 `b6df2458129b3fdc01850d83811a190b14dc7ee4c31045263f1bb209ec1bd8b3`.
Capturas e alterações anteriores preservadas. Não há Git utilizável nem AGENTS.md
nos diretórios examinados.

Leitura histórica de `diagnostico-saidas-20261109-230752-926704.json`:
sink ID 49, serial 51, perfil Pro, 24 AUX; channelVolumes AUX0=0.970315,
AUX1=0.431892, AUX6=0.000052, restantes zero; softVolumes unitários,
volume global 1, mute/softMute false. Único link de reprodução registrado:
ardour:auditioner/audio_out 2 → playback_AUX1; nenhum Master observado.
Isso não identifica AUX0 como jack 1 e não determina a matriz interna.
Speaker=0 e ausência de mute no painel são relatos do usuário; não se deduz
significado em dB ou ausência de atenuação física desse número.

Novas consultas somente leitura nesta sessão: USB/sysfs/proc acessíveis;
ALSA falha porque /dev/snd não está exposto; PipeWire responde Operation not
permitted; bridge /dev/evo16* ausente neste contexto. Nenhuma permissão,
modificação de driver, Phantom, clock, firmware, volume ou rota foi tentada.
Evidências: `stage15-evidence/leitura-isolada.json` e
`stage15-evidence/coleta-completa-isolada-final.json`. Não são leituras válidas
dos volumes atuais. A coleta combinada registra erros da bridge sem inventar valores.

Implementado `src/evolinux/output_probe.py`, separado da GUI e dos executores
antigos, cujos bloqueios permanecem:

- `collect` reúne backend ALSA/PipeWire/sysfs/proc e bridge read-only num JSON
  exclusivo; bridge inacessível não descarta as outras fontes. Sem sudo automático.
- `prepare` exige equipamento descrito, identidade USB correlacionada ao sink,
  serial atual, mapa/portas completos, volume/mutes conhecidos, formato atual
  48 kHz e canal não zerado e sem link existente. Não altera clock.
- Gerador PCM24/48 kHz/24 canais parametrizado por AUX, 1 kHz/1 s/−60 dBFS
  pico com rampas de 10 ms; demais 23 canais exatamente silenciosos.
- Transporte de reprodução preparado em função `execute`: exige digest exato do
  plano e revalida estado duas vezes antes de criar player. Usa target serial
  explícito, mapa integral, remix/fallback/reconexão desativados, sem mudar volumes
  do sink. Watchdog 5 s, terminate/kill apenas do player próprio, Ctrl+C com cleanup.
  CLI de reprodução **não exposta até a decisão do usuário**. Nenhuma função de
  execução foi chamada contra hardware; testes usam exclusivamente mocks.
- Após reprodução bem sucedida, consulta estado final; divergência é registrada,
  nunca sobrescrita por restauração cega. Sem atomicidade com outros clientes.
  Links temporários pertencem ao stream e terminam com ele. Validação do grafo
  durante áudio e confirmação de remoção efetiva ainda dependem do teste real;
  sucesso do processo sozinho não comprova som na mesa.

Primeiro teste proposto, ainda NÃO AUTORIZADO: AUX0 candidato (não jack 1), sinal
acima, sem aumento de nenhum volume nem mudança na EVO. Destino físico: entradas
de linha da mesa já cabeadas, ainda aguardando descrição do usuário de jacks,
modelo/entradas e possibilidade de observar medidores com monitoração fechada.
Parada: fim em 1 s ou Ctrl+C, watchdog 5 s. Restauração: encerrar stream e seus
links próprios, preservar todos os volumes/links existentes/matriz. Um resultado
negativo a −60 dBFS é inconclusivo: não autoriza elevar nível automaticamente.
AUX1 ocupado é recusado; canais zerados exigem plano separado e confirmação para
volume antes de qualquer exploração. Demais saídas só após primeiro caminho e
novas autorizações delimitadas, registrando também vazamento/duplicação.

Comando ÚNICO de coleta para o terminal normal, a partir desta pasta:

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3 -m evolinux.output_probe collect
```

Cria `coleta-saidas-<UTC>-<microssegundos>.json` na raiz; não toca áudio. Não pede
que o usuário transcreva IDs/volumes. Sem acesso ao nó root/0600, o erro USB fica
registrado; não executar toda a coleta com sudo, pois mudaria o contexto PipeWire.
Com o arquivo disponível, examiná-lo diretamente e gerar plano atualizado;
nunca reutilizar IDs 49/51 como atuais. Só então, com cabos conhecidos, apresentar
plano completo e pedir confirmação específica para reprodução e links temporários.

Validação: 182 testes, 165 passaram, 17 GUI ignorados por display; log em
`stage15-evidence/tests.txt`. Oito testes novos cobrem waveform/23 canais,
identidade/volumes/links alterados, ausência de confirmação, segunda revalidação,
contrato amplitude/duração, watchdog, estado posterior e saída JSON exclusiva.
A coleta real de leitura detectou inicialmente serialização de Path; corrigida
antes da coleta final e coberta por regressão. Nenhum teste novo usa hardware.

**Próximo impedimento concreto:** isolamento impede revalidar PipeWire e bridge;
aguarda coleta única do terminal normal e resposta sobre cabos/mesa. Ainda não
há execução autorizada, primeiro caminho físico comprovado nem mapa das oito saídas.

## Etapa 16 — observabilidade e atenuação separadas

Usuário relata coleta realizada no terminal normal e teste anterior de −60 dBFS
sem indicação visível na mesa. Speaker permanece 0 sem mute. Ausência de indicação
não demonstra ausência de rota. Não se atribui esse teste a uma execução desta
sessão: aqui não houve reprodução nem alteração de nível.

Checkpoint anterior às novas edições:
`checkpoints/evolinux-before-observable-test-20261109.tar.gz`, cópia /tmp;
SHA-256 `e7da3f21893f677db7294d41e71617a7c7e7058c36f31806379cb7172764fd33`.
Busca na raiz e em Documentos/CODEX não encontrou `coleta-saidas-*.json`.
O JSON de saídas mais recente visível segue sendo o das 23:07. Esse fato foi
comunicado ao usuário; NÃO se afirma ter lido a coleta nova nem se usa o diagnóstico
antigo como estado atual. Repetir busca quando houver sincronização/novo turno,
sem pedir transcrição manual ou nova coleta indiscriminadamente.

Leituras USB antigas foram inspecionadas: campo candidato Main `0080` → −128;
`0090` → −112 no codec Q8.8. Não há calibração física desse campo contra a escala
Speaker. Não usar −128/−112 como atenuações comprovadas nem converter Speaker 0
em 0 dB. Read-controls permanece somente leitura e não resolve a matriz.

Implementado `output_levels.py` e estendido `output_probe.py`:
- Orçamento de nível registra separadamente channelVolumes, softVolumes,
  volume global, mutes, nível do sinal, atenuação EVO documentada, ganho de recepção
  e limiar/margem do indicador. Não multiplica global e channelVolumes cegamente;
  global diferente de 1 exige revisão. Zero, desconhecido ou margem insuficiente
  bloqueiam execução mesmo com digest de confirmação.
- Nenhum dado de USB candidato é promovido a ganho calibrado. Matriz continua
  desconhecida; previsão depende de caminho com a transferência documentada.
  Um orçamento observável não prova rota nem funcionamento do hardware.
- Sinal parametrizado dentro de −60…−20 dBFS e 1…3 s, mantendo 1 kHz/rampas 10 ms
  e 23 canais silenciosos. Não há escada automática de nível. Cada amplitude e
  duração integram o plano e sua confirmação. A CLI de reprodução segue ausente.
- `prepare` aceita --peak-dbfs, --duration-seconds e --measurement (JSON com
  reference_dbu/evo_gain_db/receiver_gain_db/indicator_threshold_dbu/margin_db e
  fontes reference_source/evo_gain_source/indicator_source). Sem essas evidências,
  salva proposta explicitamente bloqueada; preencher números fictícios não é
  procedimento autorizado de teste real. As fixtures numéricas são só para mocks.

Referências oficiais consultadas em 2026-11-09:
https://docs.audient.com/evo16/monitoring-output-controls/ descreve volume relativo
no painel, Speaker controlando por padrão saídas analógicas 1+2 e outros destinos
no mixer. Não fornece conversão do número 0 para dB.
https://docs.audient.com/evo16/specifications/ e
https://audient.com/products/audio-interfaces/evo-16/tech-specs/ especificam DAC de
linha 0 dBFS = +12 dBu; +11.25 dBu é especificação de FONES, não de saídas traseiras.
https://docs.audient.com/evo16/evo-mixer-routing/ informa que DAW THRU ignora mixer
e volume daquele destino; não se mudou rota para contornar Speaker.

Com o fator histórico AUX0=0.970315 (−0.2617 dB), soft=1 e global=1,
−60 dBFS produziria aproximadamente −48.26 dBu SEM perdas adicionais;
−30 dBFS daria −18.26 dBu, na hipótese de ganho unitário interno. Esses números
não são medição e não consideram Speaker 0 como ganho unitário. A saída real
pode estar muito abaixo; não autorizar aumento com base apenas nessa hipótese.

Proposta condicional salva em `stage16-evidence/proposta-historica-bloqueada.json`:
AUX0 ainda candidato sem jack presumido; −30 dBFS, 1 kHz, 3 s, sem mudar volumes
PipeWire, Speaker ou matriz. Isso aumenta só o sinal gerado em 30 dB em relação
à proposta anterior e NÃO foi executado nem autorizado. Parada Ctrl+C/fim 3 s,
watchdog 5 s, encerramento só do stream/links próprios; retorno a nenhum sinal,
sem alteração persistente a restaurar. Só fechar amplitude após conhecer o
indicador e a atenuação; se ajuste de Speaker/mesa/PipeWire for necessário,
propor valores anterior/desejado, duração e restauração exatos antes de consentir.
Não pedir consentimento desta proposta histórica bloqueada como se estivesse pronta.

Pergunta física enviada: modelo da mesa; jack EVO → entrada/tipo de cabo;
ganho/pad; tipo de medidor (LED, PFL, digital); possibilidade de impedir que teste
chegue a caixas/fones. Não se pediu transcrição de IDs/volumes nem repetição da coleta.

Validação: 186 testes, 169 passaram, 17 gráficos ignorados; log
`stage16-evidence/tests.txt`. Quatro novos testes verificam desconhecido mesmo com
confirmação, nível insuficiente sem escalada, sinal −30 dBFS/3 s/limites e separação
das camadas de volume. Nenhuma chamada de player/hardware fora dos mocks.

Próximo impedimento concreto: a coleta nova não está exposta nesta visão da pasta;
faltam modelo/cabos/ganho/indicador para calcular teste observável. Execução continua
bloqueada, sem alterações de Phantom, clock, firmware, drivers, volumes ou matriz.
