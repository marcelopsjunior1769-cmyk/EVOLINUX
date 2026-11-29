# EVOLINUX — GUI da EVO 16 em Tkinter

Versão 0.5.1 com a fase 2 integrada. A GUI funciona offline e abre a aba
**Protocolo EVO 16** com Main, Cue A–D, saídas e rotas lógicas da referência
Windows. Em **Controles → Captura Linux**, abra o ensaio
`validacao-main-20261121-190152.json` ou uma coleta ABI2 de `read-controls`.
O nível Main (Speaker) tem leitura confirmada por correlação com o painel
físico no perfil USB documentado. A GUI exibe o valor decodificado em dB,
os bytes e a origem da leitura. [Validação do Main e próximo ensaio](docs/LEITURA-REAL-EVO16.md#main-confirmado-por-correlação-com-o-painel-físico).

Esta versão acrescenta diagnóstico das capturas ALSA/USB e reconstrução do teste
gravado pelo PipeWire dentro de **Identificar saídas • offline → 4 • Mixer e teste
registrado**. Use **Abrir exemplos enviados** para conferir os arquivos fornecidos
pela equipe do projeto, já incluídos no pacote. Os dados são históricos, não uma conexão atual.

Os faders continuam simulados. Instalar ou abrir esta versão não habilita volume,
roteamento ou reprodução reais. Veja [o que foi implementado e o que falta](docs/stage10.md).

O pacote atualizado contém a pasta `EVOLINUX-0.5.1`. Extraia-a em
`~/Documentos/CODEX` para conferir esta versão separadamente do projeto existente.

## Executar

Na pasta do projeto:

```bash
PYTHONPATH=src python3 -m evolinux --offline
```

Requer Python 3.10+, Tkinter e uma sessão gráfica acessível. No Ubuntu,
Tkinter é fornecido pelo pacote `python3-tk`. Não há dependências Python externas
para executar pelo comando acima. `--help` funciona sem abrir uma janela.

O mesmo comando sem opções abre a referência. Use `--simulate` para abrir
diretamente o mixer local. A opção anterior `--real` está indisponível nos
pontos de entrada da GUI durante esta etapa.

Para uma leitura pontual, execute `PYTHONPATH=src python3 -m evolinux --read-controls`
e use **Consultar agora** na aba **Phantom / Main • leitura**. A ponte ABI2
precisa estar carregada e acessível. Se o nó exigir privilégios, gere a coleta
no terminal conforme a documentação e importe o JSON na GUI. Escritas USB
continuam bloqueadas.

A referência distingue 30 coeficientes isolados de 310 associações inferidas
a partir de endereços observados em lote. Das 96 rotas, 62 são confirmadas
logicamente e 34 têm bytes previstos. Os canais de reprodução USB DAW THRU
começam em 1. Os endereços de destino da matriz, os índices legados e as portas
ALSA, PipeWire e Ardour têm numerações independentes. A associação física, a
ordem dos conectores de fone e o mapeamento no Linux permanecem pendentes.

Os JSON originais e a auditoria estão em `src/evolinux/data/phase2`. O mapa de
mixer está em `protocol_map.json` e na seção `mixer_cells` da auditoria. Os TSV
com os quadros de referência estão em `tests/fixtures/phase2/references`.

## Diagnóstico ALSA da etapa anterior

A aba **EVO 16 • ALSA somente leitura** mostra o indicador verde/vermelho de
conexão e uma tabela com placa, numid, nome, tipo e todos os valores brutos
retornados pelo ALSA. Controles enumerados também mostram os nomes das opções
selecionadas. Não há conversão presumida para dB ou associação a pré-amplificadores.
A consulta é repetida a cada dois segundos em uma thread; apenas a thread Tk
atualiza widgets. Desconexões e falhas de leitura removem os valores antigos.
USB conectado com ALSA inacessível continua indicado como conectado, com o erro
na mesma aba. Falhas da detecção mostram estado indisponível.

Requer Linux, sysfs e `libasound.so.2` acessível, além de acesso já existente a
`/dev/snd/controlC*`. O aplicativo não instala pacotes nem altera permissões ou
configurações. A placa é localizada pela ancestralidade USB no sysfs, sem índice
ALSA fixo. Múltiplas EVO 16 são enumeradas.

O backend abre `hw:N` com `SND_CTL_READONLY`, lista metadados e lê valores.
Não contém funções de escrita ALSA, não abre PCM, não usa libusb, `evoctl` ou sudo.
Os setters da API usados internamente preenchem estruturas em memória, sem enviar
valores ao hardware. Os controles do mixer continuam atuando apenas no simulador,
inclusive quando a aba real está habilitada.

Veja [os resultados da etapa 2](docs/stage2.md), incluindo as limitações da
validação no ambiente atual.

## Funcionalidades

- Oito entradas sintéticas com ganho de -60 a +12 dB, panorama, mute, solo e fase.
- Nomes editáveis: confirme com Enter ou saindo do campo.
- Medidores de amplitude sintética atualizados a cada 50 ms e master estéreo.
- Mute prevalece sobre solo; múltiplos solos podem tocar juntos na simulação.
- Fase é preservada como estado; não altera o medidor de amplitude.
- Pausa/retomada dos sinais, restauração do padrão e cenas JSON locais.
- Carregamento validado integralmente antes de substituir o estado atual.

Os valores em dB são parâmetros do sinal matemático de demonstração. Não são
conversões de controles reais da EVO 16. As oito entradas não representam um
mapeamento validado das 16 posições ALSA encontradas na documentação antiga.
Não há phantom, Smartgain, roteamento de hardware ou atualização de firmware.

## Testes

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Os testes de GUI precisam de display. Em ambiente sem display eles são
explicitamente ignorados; com Xvfb instalado pode-se usar:

```bash
xvfb-run -a env PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Veja [o relatório de validação](docs/validation.md) e
[a documentação recuperada](docs/recovery.md).

## Etapa 3 — PipeWire

Com `--real`, a aba **PipeWire** consulta exclusivamente `pw-dump` em processo
com timeout de 5 s, sem shell. Atualiza dois segundos após cada consulta, em
thread independente da leitura ALSA. Não abre streams nem modifica o roteamento.
Requer `pw-dump` já instalado e acesso existente à sessão PipeWire do usuário.
Com `--simulate` ou sem argumentos, nenhuma consulta PipeWire ocorre.

Mostra dispositivos, nós, nomes e aliases das portas, canais, direção, monitores,
links existentes com seus extremos/estado, propriedades e parâmetros disponíveis.
A tabela tem rolagem vertical e horizontal. As contagens representam portas de
captura (`Audio/Source`, direção `out`) e reprodução (`Audio/Sink`, direção `in`)
expostas no perfil atual; monitores e controles ficam fora dessas contagens.
Não se presume a quantidade de conectores físicos nem se ativa outro perfil.

A associação usa VID/PID exatos ou número de placa ALSA correlacionado ao USB
pelo sysfs, nunca apenas o nome EVO. `Format.rate` indica formato negociado;
`audio.rate`/`node.rate` são propriedades declaradas, e o clock global do grafo
é identificado separadamente. `EnumFormat` não é tratado como taxa atual.
Nenhuma dessas informações comprova o clock físico da interface.
Falhas e desconexões substituem os dados anteriores, sem preservar valores antigos.

Resultados, limites e referências: [relatório da etapa 3](docs/stage3.md).

## Etapa 4 — Mixer real

Com `--real`, a aba **Mixer real** organiza captura e reprodução em listas
separadas, com ordenação natural dos nomes e rolagem nos dois eixos. Mostra
nó/porta ID, nome, alias, posição lógica, tipo sugerido por rótulo explícito,
evidência e conexões com extremos e estado. A quantidade acompanha o snapshot;
não são inventadas portas para preencher 24 linhas quando há falha ou desconexão.
Monitores permanecem separados na aba PipeWire.

AUX0, FL, FR, índices e ordem de apresentação não confirmam conectores físicos.
Rótulos explícitos como ADAT ou Analog são identificados como metadados, sempre
com a ressalva de conector não verificado. Sem evidência, consta “Não identificado”.
A aba usa a mesma consulta PipeWire; não cria novos processos de consulta ou streams.
Medidores reais aparecem indisponíveis, sem valores sintéticos ou zero presumido.
O contrato futuro de leituras fica separado em `real_mixer.py`, sem implementação
de captura nem ativação automática.

Mapeamento, investigação das taxas e testes: [relatório da etapa 4](docs/stage4.md).

## Etapa 5 — volumes por software (simulação e planejamento)

A nova aba **Volumes • simulação**, disponível nos dois modos, oferece 12 pares
lógicos e dois fones independentes, de −60 a 0 dB (fator linear 0,001 a 1).
Todos os valores são locais; não há áudio nem operação de escrita. A seleção do
controle mostra volume pretendido, destino, operação proposta e payload.
O botão de aplicação real permanece desabilitado e não possui executor.

Com `--real`, o mesmo snapshot PipeWire investiga os nós de reprodução da EVO.
Somente `softVolumes` acompanhado de `channelMap` inequívoco gera destinos
candidatos para prévia. A escolha de destino serve apenas ao planejamento atual;
é invalidada a cada atualização para não manter IDs ou vetores antigos. Sem
metadados acessíveis, todos os controles continuam disponíveis em simulação.
Pares consecutivos são agrupamentos lógicos propostos, sem confirmação estéreo
física. Os dois fones não são associados automaticamente a nenhum par.

A simulação de volumes é independente do mixer sintético e das cenas existentes;
seus valores ficam apenas na memória da sessão e não alteram as cenas JSON.
Resultados e limites: [relatório da etapa 5](docs/stage5.md).

## Etapa 6 — controle individual offline de 24 canais

A aba **24 canais • captura offline** lê `docs/pipewire-volumes-reais.txt`,
mostra channelVolumes, softVolumes e AUX0…AUX23, e permite selecionar um dos
12 pares lógicos para simular uma redução relativa de 3 dB. Os outros 22 canais
e os zeros são preservados exatamente. Há comparação antes/depois e restauração
em memória, com validação de identidade e mapa. Não existe executor de escrita;
os controles reais permanecem bloqueados. Os valores exibidos são da captura.

[Relatório, testes e condições para teste real](docs/stage6.md).

## Etapa 7 — Saídas independentes

A aba **Saídas** contém oito faders de simulação com mute e valores dB/lineares.
Os vínculos 1–2, 3–4, 5–6 e 7–8 são opcionais e começam desligados. Fones
permanecem separados e todos os mapeamentos físicos continuam NÃO CONFIRMADOS.
A tabela mostra a captura anterior offline; com `--real`, permite consultar os
valores atuais sem escrita. O executor real permanece bloqueado incondicionalmente.

Execute `PYTHONPATH=src python3 -m evolinux` para consultar as capturas offline
somente leitura. Veja [detalhes e limitações da etapa 7](docs/stage7.md).

A aba **Saídas** distingue falha de acesso ao PipeWire, EVO ausente no snapshot
e leitura atual validada com mapeamento físico desconhecido. Veja o
[diagnóstico e resultado dos testes](docs/output-reading-fix.md).

## Etapa 8 — mapeamento físico

A aba **Mapeamento físico** registra 24 AUX, oito saídas analógicas, dois fones
e duas ópticas com evidências e incertezas. É um inventário documental offline;
nenhuma correspondência AUX → conector foi presumida. Os faders e todos os
bloqueios existentes são preservados. Veja [a investigação e o procedimento
para teste físico pendente de autorização](docs/stage8.md).

## Etapa 9 — preparação do teste físico, sem reprodução

Nova aba **Identificar saídas • offline**: checklist de segurança, registro de
simulações/observações manuais por jack e candidato AUX, confirmação documental
por registro e exportação JSON. Nenhuma confirmação habilita controle real.
AUX0 é apenas candidato para a linha 1. Sinal local preparado em
`docs/stage9/aux0-candidato-m60.wav`: 1 kHz, −60 dBFS de pico, 1 segundo,
PCM24/48 kHz/24 canais, demais 23 posições silenciosas. **Não reproduzir nesta etapa.**

[Investigação oficial, equipamentos, limites de leitura da matriz e procedimento](docs/stage9.md).
[Planilha de isolamento ainda não medida](docs/stage9/isolamento.csv).
Abrir com `PYTHONPATH=src python3 -m evolinux`. Reprodução, volumes e roteamento
continuam bloqueados; testes físicos dependem de autorização expressa futura.

Na aba **Identificar saídas • offline**, abra **3 • Captura PipeWire e prévia AUX0**
e use **Importar captura JSON do PipeWire**. Selecione, por exemplo,
`pipewire-20261108-185714.json`. A importação é local e histórica: mostra identidade,
perfil, canais, volumes, mutes, portas, links, capacidades, formato negociado e
clock registrado, sem indicar conexão ao vivo. IDs são descobertos pela identidade
USB e pelo nome do sink; mapas incompatíveis e identidades ambíguas são recusados.
Chaves JSON duplicadas idênticas são sinalizadas; valores conflitantes são recusados.

A prévia valida o SHA-256 do WAV AUX0 existente e mostra o comando candidato e
as condições pendentes. WAV ausente ou diferente bloqueia a prévia. Não há botão
para executar o comando, transporte de áudio ou liberação dos executores.
Importar não preenche confirmações de segurança nem altera os registros manuais.
A matriz interna e a correspondência AUX/conector continuam desconhecidas.

## Etapa 10 — mixer interno e teste gravado

Na aba **Identificar saídas • offline → 4 • Mixer e teste registrado**:

- **Importar ALSA/USB…** abre uma pasta com `evo-alsa-controles.txt`,
  `evo-usbmixer.txt` e `evo-usb-descritores.txt`. Cruza identidade, índices,
  unidades, quantidades e escala do driver, destacando descritores parciais.
- **Importar rota gravada…** abre `conexoes.txt` de `pw-dump -m`. Reconstrói as
  atualizações e remoções, identifica o player e a EVO sem fixar IDs e verifica
  cada ligação AUX. Compara também `reproducao.txt`, se estiver na mesma pasta.
- **Abrir exemplos enviados** carrega as capturas incluídas em
  `docs/stage10-evidence`. Não consulta o computador nem a interface.
- **Exportar diagnóstico…** salva JSON local com procedência, hashes, resultados
  e estados explícitos de histórico e mapeamento físico não confirmado.

As tabelas **Controles internos** e **Ligações do teste** têm rolagem. **O que
falta** reúne as pendências para controle real. As importações não preenchem o
checklist, não confirmam registros manuais nem liberam os executores. Uma falha
de importação remove os dados anteriores daquele diagnóstico, evitando exportar
valores antigos como se fossem da nova captura.

A importação aceita a estrutura EVO16 documentada nestes arquivos; topologias
ou escalas divergentes são recusadas para revisão. Não é um editor genérico de
mixers USB. [Detalhes e validação](docs/stage10.md).

## Etapa 11 — backend de evidências

Coleta somente leitura e comparação de controles, sem abrir a GUI:

```bash
PYTHONPATH=src python3 -m evolinux.backend collect --output /tmp/evo-leitura-nova.json
PYTHONPATH=src python3 -m evolinux.backend compare comparacao-volume-OV1oP1/antes.txt comparacao-volume-OV1oP1/depois.txt
```

O arquivo de saída deve ser novo. A coleta inclui identidade USB, configuração,
descritores e hashes, proc/sysfs e resultados/erros ALSA/PipeWire. Não grava no
hardware. O backend ALSA agora preserva índices, permissões e faixas dos controles.
Há um codec Phantom EVO16 **offline e não validado localmente**, sem transporte USB.
Saídas e Phantom reais continuam bloqueados. Veja [continuidade, checkpoint,
evidências, testes e impedimentos concretos](docs/CONTINUIDADE.md).

### Soundcraft — DAW THRU

Execute `./testar-saidas-evo16 --soundcraft` no terminal da sessão gráfica. A aba
consulta as oito rotas de linha e oferece configuração individual ou em lote,
volumes PipeWire e restauração. O [diário consolidado e o plano Ardour](docs/SOUNDCRAFT-DAW-THRU.md)
descrevem a operação e a validação simultânea.
